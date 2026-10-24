from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-180/record-golden'
pins = {
    'tests/unit/risk/test_r10_record_golden.py': 'bb2b0b706919297226fadf50866c51a54cbac371a603799d313fce522474bae8',
    'tests/fixtures/risk/r10-approved-check-v2.json': '46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec',
}
legacy = 'tests/fixtures/risk/r10-approved-check-v1.json'
legacy_pin = '34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc'
assert hashlib.sha256((tree / legacy).read_bytes()).hexdigest() == legacy_pin
for name, pin in pins.items():
    assert hashlib.sha256((tree / name).read_bytes()).hexdigest() == pin
assert hashlib.sha256((out / 'independent-review.json').read_bytes()).hexdigest() == '3629bbb3fcd7df61cf2bd56695130813a4c1f8c29812af664770bfc15e97034d'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
assert not git('diff', '--cached', '--name-only')
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: residual source checkpoints on PR9:
  GLOSSARY recovery published49bd550a: full0525 and fullKR1 are both verbatim ordered
  subsequences of the253289-byte union; independent review closed. Original guard states,
  namespaces, data/history/brain terms and all KR1 additions retained; damaged raw preserved.
  R10 literal v2 now ready and independently reviewed: exactly the two approved count-report
  leaves and dependent hash differ. Legacy v1 bytes and typed readback remain intact. Five
  actual Windows PASS/0errors/skips, Ruff/format/strictmypy1 PASS, all316 production pins
  unchanged; source and69 native module origins verified. Root read the complete diff and
  retained every original hash/typed/current-byte assertion. Native joint closure still pending.
  Architecture source remains separately owned by kr4_review. Peer reviews found two escapes
  in its proposed typed exception (name shadowing and same-line branch masking); ten genuine
  new failures were demonstrated before narrowing. Do not commit/relabel that part until its
  final checks and independent review close. H4 execution remains unreleased, no full gate runs.
  NEXT finish architecture review, commit exact test-only scope, archive complete repaired tree,
  run122 glossary failures plus three edited test modules once on native Linux. Preserve180RED.
'''
assert 'residual source checkpoints on PR9' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *pins, 'docs/HANDOFF.md'], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {*pins, 'docs/HANDOFF.md'}
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = out / 'commit-message.txt'
message.write_text('test(risk): preserve legacy record and pin corrected count report\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, pin in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == pin
assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + legacy], cwd=tree)).hexdigest() == legacy_pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
record = {'head': head, 'files_sha256': pins, 'legacy_v1_unchanged': True, 'root_and_peer_reviews_closed': True, 'native_pending': True}
(out / 'source-commit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
