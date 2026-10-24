from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
record = json.loads((cache / 'integration-refusal/result.json').read_text(encoding='utf-8'))
assert record['baseline'] == {'total': 3, 'passed': 0, 'failure': 3, 'error': 0, 'skipped': 0}
assert record['after'] == {'total': 7, 'passed': 7, 'failure': 0, 'error': 0, 'skipped': 0}
assert all(hashlib.sha256((tree / name).read_bytes()).hexdigest() == pin for name, pin in record['hashes'].items())
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
assert not git('diff', '--cached', '--name-only')
assert set(git('diff', '--name-only').splitlines()) == set(record['owned_files'])
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: PR9 coherent review is OPEN/DRAFT/unmerged:
  https://github.com/prositesa/crypto/pull/9, codex/phase4-integration; combines preservedPR4..8.
  New unsupported-cost finding REPAIRED: only existing BYBIT_LINEAR/OKX_SWAP model budgets
  whitelisted; booklegacy/raw explicitly CALC_FAILURE on unsupported models, independentverifier
  ValueError. No Kraken cost/conversion/account/entry authority invented. Baseline3genuine
  assertionFAIL before repair ->7WindowsPASS (5newdistinct+2existingpositive controls),0skip;
  sourcepins stable, scopedRuff/format/strictmypy4PASS. Equivalent assert/style cleanup proven
  normalizedASTequal; originalrawRED/toolstyleRED retained. Root+independentfinaldiff reviewed.
  Binance numericalbranches +allother top-level AST unchanged, modeledpositive calculations
  unchanged. Earlier mergedsourcee9 financialLinux11PASS1255pinsunchanged causallyreused;
  not repeated after guard-only change. Evidence integration-refusal/result.json and reviewers.
  Known Linux debt separately proven EXACT acceptedB1ledger:5FAIL/3collect/6mypy/115skip,
  fingerprint/owner equality,9causalfilesunchanged. DeferredL6/L7, no vault edits/ledgerrelaxation.
  NEXT freeze THIS committed source once; only7affected nativeLinux checks, then ONE unchanged
  coherentfullgate +currentARM and targetedchangedP5thorough10000. OriginalR14thorough continues
  on0525; no oldjob restart, no fullphaseapproval or mainmerge. Root owns git/HANDOFF; reviewer
  sourcefiles FROZEN pending nativecheck. Source/main refs remain independently recoverable.
'''
assert 'New unsupported-cost finding REPAIRED' not in text
text = text.replace(marker, marker + block, 1)
lines = text.splitlines()
for index, line in enumerate(lines):
    if line.startswith('| Coherent phase4/venue integration review |'):
        lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration PR9 | Fourpublishedrefs assembled; unsupportedcost refusal repaired/reviewed,7WindowsPASS/toolsPASS,11mergedLinuxcostPASS reused. Sourcefreeze +7nativeLinux next, thenONEfullgate/currentARM/changedP5thorough. Main usermerge only. |'
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = cache / 'integration-refusal-message.txt'
message.write_text('fix: refuse unsupported cost models in combined pool budgets\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *record['owned_files'], 'docs/HANDOFF.md'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
(cache / 'integration-refusal/source-commit.json').write_text(json.dumps({'head': head, 'source_pins': record['hashes'], 'pr': 'https://github.com/prositesa/crypto/pull/9', 'main_merged': False}, indent=2) + '\n', encoding='utf-8')
print('FROZEN', head)
