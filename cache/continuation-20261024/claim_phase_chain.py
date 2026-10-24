from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: CONTINUE AUTHORIZED THROUGH PHASE5, NO HANDOVER QUESTION.
  User reaffirmed "وليس متكملت عالمرحله الخامسه ليش وقفت واخذت أذن". Continue autonomously;
  Phase4 H4/V remains a real prerequisite, not a user approval request. All302 closed mutation
  results and previous gates are reused. New work now: independent R0-R8 eligible174 release
  review (handoff_audit); R11 first100 pending original rows (kr4, extension-v4a) and next100
  (mv14c, extension-v4b), disjoint cache-only ownership. Root prepares unexecuted R11 eligible57
  for bounded native execution, not old302. No routine replay or weakened policy.
  CLAIMED independent P5-E0 GUARDRAIL PREPARATION on planned codex/p5-e0-guardrails branch:
  tests/architecture/rules/exec_static.py, tests/architecture/test_exec_static.py and exact
  scope/contract/security test files listed by E0 if needed; no product/order code, grant or
  live action. Preserve completed P5-P1/P2 (Claude laneB,27 verification+11 tables), no reread
  of official pages or fake rebuild. This prepares the next task for review; no Phase5/E0
  acceptance or prerequisite waiver before P4-V GREEN. Canonical checkout/cache/shared Claude
  memory remain owner. Root writes HANDOFF/decisions/Git; agents never edit shared files.
'''
row = '| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT; planned codex/p5-e0-guardrails | CLAIMED before source edits, isolated draft review branch after claim sync; architecture/contract/security tests only, no product/order code or grant. Reuse P5-P1/P2. P4-V remains acceptance prerequisite, no routine user permission. |\n'
decision = '''

## 2026-10-24 — Continue the phases without a new permission pause

- User: «وليس متكملت عالمرحله الخامسه ليش وقفت واخذت أذن».
- Reaffirms the existing authorization to continue unfinished tasks and chain the phases
  without a routine handover or permission question. Preserve passed evidence and continue
  independent claimed branches in parallel. This does not declare an unpassed gate green,
  merge a review branch into main, or authorize LIVE trading.
- Handling: finish unexecuted P4-H4/V work and prepare independent P5-E0 guardrail tests on
  a separate review branch; reuse the completed P5-P1/P2 preparation. Enter dependent work
  when its recorded prerequisite passes, without asking the user again.
'''
message = cache / 'phase-chain-claim-message.txt'
message.write_text('docs: claim continuing phase gates and independent P5 guardrail preparation\n', encoding='utf-8')
states = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CONTINUE AUTHORIZED THROUGH PHASE5' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    table = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(table) == 1
    text = text.replace(table, table + row, 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    answers = tree / 'docs/spec/readme-answers.md'
    original = answers.read_bytes()
    assert len(original) > 100_000 and b'Continue the phases without a new permission pause' not in original
    answers.write_bytes(original + decision.encode('utf-8'))
    assert answers.read_bytes().startswith(original)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md'], cwd=tree, check=True)
    assert set(git('diff', '--cached', '--name-only').splitlines()) == {'docs/HANDOFF.md', 'docs/spec/readme-answers.md'}
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    states.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
(cache / 'phase-chain-claim.json').write_text(json.dumps(states, indent=2) + '\n', encoding='utf-8')
print(json.dumps(states), flush=True)
