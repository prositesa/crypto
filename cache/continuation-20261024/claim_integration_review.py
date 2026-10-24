from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
record = json.loads((cache / 'linux-archives/SHARED-HOST-PRIVATE-REPAIRED/result.json').read_text(encoding='utf-8'))
assert record['exit'] == 0 and record['unchanged'] is True
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: CLAIM exact coherent review assembly BEFORE merges:
  codex/phase4-integration at .claude/worktrees/codex-phase4-integration, started from published
  canonical9e0a31583. This is a review copy inside originalCRYPTO, SAME memory/cache/sync,
  main untouched. Taskbranches/PR4/5/6/7/8 remain preserved and independently reviewable.
  Shared native Linux now49distinctPASS:48valid originalcases reused +onlyfailedprivateURL
  node1PASS on9e0a31583,1185sourcepinsunchanged. Full49 NOT replayed; originalRED/INFRA retained.
  Inputrefs: canonical9e0a31583, KR1bf0451556, MV8335dfc5bc, KR5ec8d8b5f7, H1/H2856dc85d0.
  Native shared fixes complete; exactadf1 configrows reused. AST preflight identifies onlyone
  jointlychanged financialfunction, risk_money.cost_to_open: preserve KR1rowmaps/refusals and
  H2rawopening_cost +oneouterround, normalize onlydocumented refusalwording. Other financial
  methods are disjoint; retain MV8tiercapacity128 and KR1typedinputs. HANDOFF conflicts must
  retain bothbranchupdates/claims/evidence; no discarded source, reset/rebase/forcepush.
  Root owns integration git/semanticresolution and currentHANDOFF; reviewers read-only until
  a specific disjoint assignment. NEXT merge published taskrefs in reviewcopy, inspect semantic
  overlap/unsupportedKraken cost boundaries, focused affectednativechecks, then ONE unchanged
  authoritative combined full gate. R14thorough still running;925ARM source0525 is bounded
  prior evidence, not integratedapproval. No phaseacceptance/mainmerge claim.
'''
for folder in (root, tree):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM exact coherent review assembly BEFORE merges' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(board, board + '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration | CLAIMED before merges; base9e0a31583 +published KR1/MV8/KR5/H1H2 refs. Shared49LinuxPASS; one costkernel semantic overlap under review. Focused resolution then ONE combined full gate; user merges main. |\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
message = cache / 'integration-claim-message.txt'
message.write_text('docs: claim coherent integration review and reuse verified shared closure\n', encoding='utf-8')
results = []
for folder, branch, new in [(root, 'claude/project-status-remaining-dd262f', False), (tree, 'codex/phase4-integration', True)]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only')
    assert git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    head = git('rev-parse', 'HEAD')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', *(['-u'] if new else []), 'origin', branch], cwd=folder, check=True)
    results.append({'branch': branch, 'head': head, 'main_merged': False})
(cache / 'integration-claim-result.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results, indent=2))
