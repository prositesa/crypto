from pathlib import Path
import hashlib
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-h3'
cache = root / '.cache/continuation-20261024/h3-recovery'
review_path = cache / sys.argv[1]
review = json.loads(review_path.read_text(encoding='utf-8'))
assert sys.argv[2] == 'reviewed-closed'
pins = {
    'src/trader_domain/risk_evaluate.py': '0183a21fca02328e18e23d17c8c6ac3465aa496b88a145ee7fb47e1d2520ffa8',
    'src/trader_domain/risk_verify.py': 'b99b6c22f9693f41f094ff00795c41bdf44619fd93c3c94a5603dfcea7646309',
    'tests/unit/risk/test_hardening_gates.py': '685ec9aa9d5ee69e6f407060c98adc07683ddd1dc496b94974aeefceddf1a3b9',
}
assert review['status'] == 'INDEPENDENT_H3_REVIEW_CLOSED'
assert review['files_sha256'] == pins
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/p4-h3-recovery'
assert git('rev-parse', 'HEAD') == 'd95cd255017737eab4da563ff6250a5c5717a8e1'
assert not git('diff', '--cached', '--name-only')
assert set(git('diff', '--name-only').splitlines()) == set(pins) - {'tests/unit/risk/test_hardening_gates.py'}
assert git('ls-files', '--others', '--exclude-standard') == 'tests/unit/risk/test_hardening_gates.py'
for name, pin in pins.items():
    assert hashlib.sha256((tree / name).read_bytes()).hexdigest() == pin
root_review = {'status': 'ROOT_REVIEW_CLOSED_NO_FINDINGS', 'pins': pins,
               'peer_review_path': str(review_path), 'peer_review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(),
               'review': ['Complete eight-function financial diff and new direct gate/boundary controls read',
                          'Held spec freshness/future refusal, held measured-depth check and actual-underlying sessions are independently enforced',
                          'Session brake uses existing sizing helper; independent verifier separately chooses scheduled underlyings',
                          'Exact Fraction quantity/risk assertions at +/-3600s, inside and outside; resealed unbraked approval negative',
                          'Original saved test preserved; actual survivor retained and strengthened native L0 controls causally killed',
                          'No scope grants, writes, profiles, limits or unrelated financial files changed'],
               'acceptance': 'Focused Windows causal union only; immutable native Linux proof and final phase gates pending'}
(cache / 'root-final-review.json').write_text(json.dumps(root_review, indent=2) + '\n', encoding='utf-8')
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: H3 saved hardening recovered and independently reviewed.
  The original 53,479-byte test is preserved. Actual baseline: 159 PASS, 6 FAIL, no errors/skips;
  selective changes fixed held-spec age/future, independent held proxy depth and underlying
  session gating. Full original cohort then passed 165 on that intermediate source.
  Peer review found D17's near-session brake still keyed to the family label. Actual 12-case
  regression baseline was 4 PASS/8 FAIL, then 12 PASS after the minimal engine/verifier fix:
  exact Fraction quantity/risk at both sides of the inclusive 3600-second boundary, plus a
  resealed unbraked approval rejected independently. risk_sizing.py and other source untouched.
  Final Windows causal union is 177, not a claimed single final Windows campaign: 154 original
  cases retained, 11 strengthened original cases rechecked, 12 new D17 cases. Seven fresh causal
  reversals were killed by assertions, baseline/restored 4 PASS; an earlier L0-only survivor is
  preserved and its missing direct gate assertion repaired. No import failures counted as kills.
  Scoped Ruff/format/strict mypy passed. Peer and root reviews closed on the three pinned files.
  Evidence: .cache/continuation-20261024/h3-recovery/; no grants, writes, profiles or limits changed.
  NEXT commit/archive, native Linux full new H3 file once (177 cases), then publish draft PR.
  H4 and final V remain pending. Existing source180 full gate is separate; main is user-merge only.
'''
assert 'H3 saved hardening recovered and independently reviewed' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
message = cache / 'source-commit-message.txt'
message.write_text('fix(risk): harden held facts and scheduled underlying brakes\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *pins, 'docs/HANDOFF.md'], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {*pins, 'docs/HANDOFF.md'}
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, pin in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/p4-h3-recovery'], cwd=tree, check=True)
result = {'head': head, 'files_sha256': pins, 'root_review_sha256': hashlib.sha256((cache / 'root-final-review.json').read_bytes()).hexdigest()}
(cache / 'source-commit.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
