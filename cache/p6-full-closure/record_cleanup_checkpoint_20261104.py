from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()

def replace(prefix, text):
    positions = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(positions) == 1, prefix
    lines[positions[0]] = text

replace('- ROOT current2026-11-04:', '- ROOT current2026-11-04: Phases 5/6 remain fully OPEN. Admin/safety733 has 106 PASS on each platform. EJ0fa full gate is GREEN: 46686 PASS plus the existing allowed skip on each leg (raw7e63960b); kernel/live full gates continue. P6 e3 ARM4 qualified policy PASS; x862 new cases originally failed overlay-path DATA, now fixture-only9b703 repair gives x862 PASS c9c85615, changed ARM2 running. FinancialV3 gives 11 PASS/1 FAIL on each platform; exact positive load timeout under diagnosis, no gate upgrade. Cleanup: 6901 local files/491469284B deleted; 6052 remote current paths/98475663B deleted, additional514 bytecode paths already absent remotely. Old-phase duplicate snapshot cleanup continues; unique evidence, plans, archives and unfinished work preserved.')
replace('- **Generated cache cleanup CURRENT', '- **Generated cache cleanup CURRENT (ROOT01a187fc / win-naji; user2026-11-04):** Previous verified batches:270 generated type-cache files/373366123B plus6117 redundant frozen tracked copies/102343177B locally removed; matching remote28+6024 deletions via ordinary sync-state e9fed2f08/9189f735. New bounded batch:514 generated .pyc files/15759984B from130 old __pycache__ folders in continuation-20261024,p4-impl,review-p4, latest modified2026-10-30; all paths/types/mtime/bytes checked, no source/evidence/ZIP selected. A transient Windows report replace failure was recovered from the complete checked temporary report after239 deletions; all514 removals verified. Exact matching remote inventory found514 already absent,0 different versions,0 remote deletion; no empty commit. Totals6901 local files/491469284B and6052 remote paths/98475663B. Proofs old-bytecode-cleanup-20261104.json +remote-old-bytecode-cleanup-20261104.json under shared p6-full-closure. Broader legacy frozen-duplicate planner under active Root/helper claim; current work and unique evidence remain protected. No history rewrite/active-lock break/global deletion waiver.')
replace('- **P5 E5 existing-only native EJ owner CURRENT', '- **P5 E5 existing-only native EJ owner CURRENT (ROOT01a187fc / win-naji):** Original994528/2047ZIP269f causal1FAIL2376 preserved; actual0fa/201diff/static3GREEN/native59 PASS each retained. Full gate P5-EJ-EXISTING-FINAL-FULL FINISHED GREEN: A46686/B46686 plus the existing sole allowed skip each, exact2045-file ZIP6561/source0fa and image held, raw7e63960b200e4e8b7d911e2461f472ef261464884fb391344a3716467e90a517. Native existing_only flock/no active-lock-spare creation semantics retained. Final actual SIZE/dependency order/SAME integrated disposition/main/release/phase remain OPEN; this is component gate evidence, not full Phase5 closure.')
replace('- **P5 E17 native financial read/prepare CURRENT', '- **P5 E17 native financial read/prepare CURRENT (ROOT01a187fc / win-naji):** Original blocked writer baseline73a ARM1 FAIL a686e150; V2 mutable-budget None/5000 drift baseline9c332 ARM2 FAIL f96e1d39 retained. Captured-budgetV3 adopted02c405668 after both causal failures, SAME source review CLOSED0; actual first12 gives11 PASS/1 FAIL on each platform, ARMraw374598db/x867353d2e1. Sole failure is positive repo.load(wait_timeout_ms=500) timeout in test_bounded_reads_match_legacy_and_zero_argument_native_fences_still_publish; the11 blocked/drift/control cases passed but full focused result remains RED. Cache-only diagnostic lease native_ej_existing: NEW diagnostic-v3-load-cost test under existing financial packet, delegates original methods and preserves500ms/all12 original assertions; timing evidence is diagnostic UNQUALIFIED, no acceptance or production optimization by speculation. Whole native publication/Engine ownership remains OPEN.')
row = [i for i, line in enumerate(lines) if line.startswith('| Generated cache cleanup')]
if row:
    assert len(row) == 1
    lines[row[0]] = '| Generated cache cleanup | ROOT01a187fc / p6_helper_runtime / win-naji | Verified6901 local files/491469284B removed; remote6052 paths/98475663B removed, additional514 bytecode paths already absent. Broader old-phase duplicate snapshots planned conservatively; unique evidence protected. |'
assert path.read_bytes() == original, 'Concurrent HANDOFF edit; reread rather than overwrite'
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: record verified old-cache cleanup and terminal component checks'], cwd=root, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=root, check=True)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
raw = memory.read_bytes()
text = raw.decode('utf-8')
old = [line for line in text.splitlines() if line.startswith('CURRENT2026-10-30 user transfer:')]
assert len(old) == 1
new = 'CURRENT2026-10-30 user transfer: Current2026-11-04 ROOT01a187fc/win-naji owns full5+6 parallel then7/8 through19. Current HANDOFF controls all status/claims; preserve earlier evidence and do not replay unchanged passed work. Admin/safety733106 PASS each; EJ0fa full gate46686 PASS each plus existing allowed skip, raw7e63960b. Kernel/live full gates still running. P6 actual e3 policy ARM4 PASS, x86 new2 overlay fixture failures retained; test-only data_dir9b703 repair x862 PASS c9c85615, ARM2 running. FinancialV3 actual11 PASS/1 FAIL each, positive repo-load timeout under diagnostic-only lease; all old causal failures retained and full result RED. Generic RetainedJobA309 lines adopted a02e6/native pending; B380 cached, SAME source review74a63 CLOSED0 with composition/reap/final SIZE debt. User explicitly requested deleting obsolete caches both local and GitHub: verified6901 local files491469284B removed, remote6052 paths98475663B deleted through ordinary history-preserving state commits; extra514 old .pyc already absent remotely. Original ZIPs/manifests/unique evidence/plans/unfinished source preserved. Broader old snapshot cleanup tool active, no blanket deletion. Claude now claims B1/O1/O2 classification separately; Root cached candidate must not duplicate his current branch. E17 before SI9; all remaining phase acceptance/review/mutations/release/router/deploy/P0 remain OPEN, no LIVE/paid/user-only waiver.'
assert memory.read_bytes() == raw
memory.write_text(text.replace(old[0], new), encoding='utf-8')
print(json.dumps({'handoff_committed': True, 'shared_memory_updated_in_place': True}))
