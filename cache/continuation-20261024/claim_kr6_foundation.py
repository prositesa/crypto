from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-kr6-public-foundation'
cache = root / '.cache/continuation-20261024'
assert not (tree / 'src/trader/adapters/kraken/outcomes.py').exists()
assert not (tree / 'src/trader/adapters/kraken/budget.py').exists()
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: CLAIM KR6 public-read foundation BEFORE source edits,
  codex/kr6-public-foundation inside .claude/worktrees/codex-kr6-public-foundation, base5c3b877fb
  (same source1f9706). Genuinely absent modules, confirmed no separate active KR6 owner; existing
  broad MV/KR continuation belongs to this root. This is independent OFFLINE implementation and
  review preparation, NOT full KR6 acceptance/adoption: MV8/KR4/KR5/LA-KR1 acceptance gates remain
  dependencies (KR plan1306-1317). Full integrated1f source stays immutable while its gate/ARM run.
  kr4_review owns ONLY new kraken/outcomes.py, budget.py and new tests/unit/adapters/kraken/
  test_outcomes.py,test_budget.py plus exact captured fixture copies/dataREADME/package init if
  needed. Native five REST error shapes, charts text/WS alert, fail-closed unknown/malformed,
  history rate-limit-reset seconds; venue public_rps policy2 and shared600s public REST stop on
  429/1015/403, using L0 OutcomeClass/Clock. No network, auth/signing/private/write paths or URLs;
  no grants, settings, other adapters, risk or frozen1f changes. Existing keyless error fixtures
  reused byte-exact, with trim/source labels retained; not full46960book replay evidence.
  Root owns all git/HANDOFF, handoff_audit independent semantic review; focused tests and causal
  K6-5 mutation before publishing a draft. No duplicate fullgate for this preparatory slice.
  P5 on integrated1f is terminal nativeGREEN10000 generated cases/0failure/0invalid; wrapper1
  was ONLY old 'passing examples' statistics syntax. Saved raw uses '10000 passing'; original
  parser result preserved, corrected offline with zero test reruns,1255pins reverified.
  Combined full gate/ARM still running; old R14 thorough continues separately. NEXT finish
  bounded foundation+review while monitoring existing jobs, then source-scoped draft and sync.
'''
for folder in (root, tree):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM KR6 public-read foundation BEFORE source edits' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(board, board + '| KR6 public-read foundation, offline preparation | win-naji; Codex01a16a93 ROOT / kr4_review; codex/kr6-public-foundation | CLAIMED before edits; two new modules and new native tests/fixtures only. Error classifier + shared public REST governor; full KR6 dependencies/acceptance still pending, no runtime adoption. |\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
message = cache / 'kr6-claim-message.txt'
message.write_text('docs: claim independent Kraken public error and budget foundation\n', encoding='utf-8')
results = []
for folder, branch, new in ((root, 'claude/project-status-remaining-dd262f', False), (tree, 'codex/kr6-public-foundation', True)):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only')
    assert git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', *(['-u'] if new else []), 'origin', branch], cwd=folder, check=True)
    results.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
(cache / 'kr6-foundation-claim.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results))
