from pathlib import Path
import subprocess
import json

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024/gate-closure-180'
message = cache / 'golden-edition-claim-message.txt'
message.write_text('docs: preserve legacy golden and claim corrected fixture edition\n', encoding='utf-8')
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: residual golden scope extension BEFORE edits:
  handoff_audit owns tests/unit/risk/test_r10_record_golden.py AND new
  tests/fixtures/risk/r10-approved-check-v2.json on PR9. The original v1 stays byte-exact
  (4015B, SHA34ed528f/bodyef77487e) with literal and typed-readback coverage retained.
  Independent fresh native probe and separate stdlib proof agree: ONLY VENUE open-position
  used0.001->1/headroom5.999->5 atlimit6, plus dependent record hash. All operands, prices,
  fees, quantity0.001, decision and input/policy/derived/limit hashes match exactly.
  This is the approved H2 instrument-count correction (RK-S4b), not a new arithmetic change.
  V2 is a prewritten literal4007B/SHA46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec,
  body0a0fc932e75c7e5adedd2993f593bcae22397a0efa8b5ab4c908a961da264e9d. Current comparison adds
  explicit count-row assertions; both editions get independent stdlib file/body and typed
  readback checks. No expected fixture/hash generated during tests, no product edits.
  NEXT sync this scope, apply reviewed two-leaf literal edition and test-only update, five
  focused cases/static checks, independent review then root immutable Linux repair union.
'''
result = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('diff', '--cached', '--name-only')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'residual golden scope extension BEFORE edits' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    path.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    result.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
(cache / 'golden-edition-claim.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
