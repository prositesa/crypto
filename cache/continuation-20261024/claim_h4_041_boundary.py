from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/h4-execution/packs/r9-reviewed'
message = out / '041-claim-message.txt'
message.write_text('docs: claim missing economic depth boundary witness\n', encoding='utf-8')
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: CLAIM H4 survivor041 witness BEFORE source edit.
  NativeR9 exec66056/PID23456 TERMINAL EXIT0:129candidate kills+1SURVIVED041,80green groups,
  full1257 source/private restore. Handoff raw audit pending; no survivor credit or equivalence.
  Exact defect: economic depth freshness <=BookTerms.max_price_age_ns becomes strict<.
  Existing15-case freshness test correctly probes min(defaultbook10s,externalgate5s), so the
  independent5s liquidity gate masks10s equality. Preliminary conditional-only proposal was
  corrected BEFORE any edit after reading the separate unconditional liquidity gate.
  ROOT owns ONLY tests/unit/risk/test_engine_boundaries.py on PR9 for one NEW3case test:
  tighten fixture BookTerms age10s down to default gate5s (never raise gate/default/limit),
  then depth ages5s-1ns/exact5s/5s+1ns expect .750/.750/refusal. All15 original tests/functions
  and runtime source remain byte/AST unchanged; valid current BookTerms/guard lineage checked
  read-only by root+handoff. No forced invalid data or producer implementation transplant.
  NEXT sync claim, add test-only function, verify pristine3 first, exact041 assertion kill3,
  restore and recheck3 on native Linux; causal/source diff review. Reuse129 unaffected results.
  Remaining94 actual native job still exec44180/PID19548, bundle1640eb01, independently audited
  by kr4 after terminal; read result files before starting any job. No duplicate old campaigns.
'''
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM H4 survivor041 witness BEFORE source edit' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(board, board + '| H4 R9 economic depth equality witness041 | win-naji; Codex01a16a93 ROOT; PR9 | CLAIMED before edit: ONLY tests/unit/risk/test_engine_boundaries.py new3case conservative policy boundary; original15 unchanged, source/defaults/limits untouched. Sync then native3 baseline/041kill/restore3, no whole replay. |\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    print(branch + ' ' + git('rev-parse', 'HEAD'), flush=True)
