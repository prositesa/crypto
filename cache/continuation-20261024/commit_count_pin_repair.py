from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
proof = cache / 'integrated-arm-determinism'
review = json.loads((proof / 'independent-final-review.json').read_text(encoding='utf-8'))
static = json.loads((proof / 'pin-static.json').read_text(encoding='utf-8'))
assert not review.get('issues', [])
assert all(item['exit'] == 0 for item in static['checks'].values())
test = 'tests/unit/risk/test_determinism.py'
assert hashlib.sha256((tree / test).read_bytes()).hexdigest() == static['test_sha256'] == '1b5bdf9e72321c73d5bcf404d667b1389177186f77886994887ae0ccf239da6c'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
assert git('diff', '--name-only') == test
assert not git('diff', '--cached', '--name-only')
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: H2 count-report determinism pin repair SOURCE FROZEN.
  ONLY tests/unit/risk/test_determinism.py changed:10justified outputhashliterals, provenance,
  ScopeKind nativeimport and explicit uniqueVENUE limit6/used3/headroom3 BEFORE hashes.
  All6input/policy/derivedpins unchanged; allbuilders/cases/originalassertions preserved.
  Independent semanticJSON whitelist and finalwholeASTreview CLOSED/issues[], all316production
  files match1f withnoextras. NewtestSHA1b5bdf9e72321c73d5bcf404d667b1389177186f77886994887ae0ccf239da6c.
  ScopedRuff/format/mypy1filePASS; no newproductmath/limits/ledger or approvalchanges.
  Exact75distinct failedARMnodeIDs extracted fromnative rawreport (not76wrapperfindings),
  integrated-arm-determinism/selection.json. NEXT native x64 ONLY75failedcases on thiscommit,
  then unchanged currentARMcommand, reuse unaffected/source-scoped proofs and P5native10000.
  Only after green native/ARM run authoritativefullgate. Original1fARM RED851/75 and identical
  onefailedLinux probe remain; oldwholecancelled/sourceunchanged/0credit. No blindregeneration.
  KR6 offline foundation continues in its separatelyclaimednewfiles; oldR14thorough unchanged.
'''
assert 'H2 count-report determinism pin repair SOURCE FROZEN' not in text
text = text.replace(marker, marker + block, 1)
path.write_text(text, encoding='utf-8', newline='\n')
message = cache / 'count-pin-repair-message.txt'
message.write_text('test: pin corrected position count reporting without changing risk math\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', test, 'docs/HANDOFF.md'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
(proof / 'source-commit.json').write_text(json.dumps({'head': head, 'test_sha256': static['test_sha256'], 'production_changes': 0}, indent=2) + '\n', encoding='utf-8')
print('FROZEN', head)
