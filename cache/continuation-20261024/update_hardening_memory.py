from pathlib import Path

path = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
raw = path.read_bytes()
old = b'H1/H2savedpartialdelta inventories read-onlyunderway, no hardeningcodeapplied/newcampaign.'
new = b'''H1/H2savedpartial recovery now CLAIMED before edits in f6424c666, separate branch
codex/p4-hardening-recovery under canonical .claude/worktrees/codex-p4-hardening.
Root owns shared evaluate/verify; handoff_audit owns state+bypass test, kr4_review owns
book/money/sizing+arithmetic test. Frozen baselines H1 44PASS15actualFAIL, H2 1PASS10actualFAIL,
zero collection/import errors. Selective fixes now H1 64distinctPASS + H2 11PASS. H1cleanup
20affected rechecks no new unique credit, Ruff/format/strictmypyPASS. Shared compatibility
300PASS5FAIL + owned368PASS1FAIL expose saved unconditional moneyquantum reservation bug;
inverse100/3asset-per-contract counterexample also causally reproduced (2 allowed,3 valid).
Native PoolCost whole-order rounded-margin+exact-fee inversion under implementation/review,
no limit/default relaxation. Read newest HANDOFF/actual source pins before continuing;
6oldboundaryFAIL and originalINFRA/staticRED preserved, full Linux hardening acceptanceOPEN.
Canonical docs checkpoint4e124f10d publishedPR4; gate sources/archives unchanged.'''
assert raw.count(old) == 1
path.write_bytes(raw.replace(old, new))
print('Updated existing project_pr-workflow.md in place; no new memory file.')
