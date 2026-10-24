from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-180/architecture'
pins = {
    'tests/architecture/test_venue_static.py': '087f1c4d6a50b973c0d38c2b9f03c1891209831fede66a76845ae4c1660d2ef3',
    'tests/unit/ctl/test_market_scope.py': '319edeb6b1a7305268bc2b2f4f86cc8683f50cd7e43dae7617069b51e9c7f00e',
}
for name, pin in pins.items():
    assert hashlib.sha256((tree / name).read_bytes()).hexdigest() == pin
peer = out / 'handoff-independent-review.json'
assert hashlib.sha256(peer.read_bytes()).hexdigest() == 'b002834d67ad03ea9def5703b2595c99d9f1756b2e0f82898b965d92510a85f3'
review = json.loads(peer.read_text(encoding='utf-8'))
assert review['status'] == 'CLOSED' and review['issues'] == []
receipt = {'status': 'CLOSED', 'source_sha256': pins,
           'reviewer': 'root', 'peer_sha256': hashlib.sha256(peer.read_bytes()).hexdigest(),
           'review': ['Read final typed lineage/identity/branch-node implementation and precision controls.',
                      'Only exact AST comparison identity is exempt; same-line foreign comparisons remain findings.',
                      'Exact MarginModel import, type/subject lineage and no rebinding required.',
                      'Ordinary guard table and detector retained; no production/scope/grant changes.',
                      'Market checks account for the exact already granted OKX origin and preserve old host assertions.'],
           'bounded_windows_evidence': '84 distinct venue controls from preserved54 and final30; ctl0/fcntl INFRA',
           'acceptance': 'Native selected107 scanner/ctl cases pending; not a full gate or phase acceptance.'}
(out / 'root-independent-review.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()

assert git('branch', '--show-current') == 'codex/phase4-integration'
assert git('rev-parse', 'HEAD') == '0395ba44bc714afe686541a25afe57e249d49c7e'
assert not git('diff', '--cached', '--name-only')
assert set(git('diff', '--name-only').splitlines()) == set(pins)
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: residual architecture source review CLOSED.
  VEN-1's exact typed MarginModel discriminator is recognized only with the native import,
  earlier refusing type guard and same-subject binding. Root/peer found real shadowing and
  same-line masking escapes in the first proposal; ten actual assertion failures were shown
  before the final repair. Exemption now uses exact AST node identity. Ordinary15-site table
  and original detector semantics retained. Windows84 distinct causal union, not104 or a
  full final run; exact final30 controls PASS. Native ctl is still pending (Windows fcntl
  collection is INFRA and earns0). Existing OKX exact origin grant is accounted for, with
  twelve new copied/wrong/private-origin negatives; no scope/grant/settings/runtime edits.
  Independent final review b002834d and root review closed; all316 production files unchanged.
  NEXT archive committed corrected source; run only122 old glossary cases, venue84, ctl23
  and record5 once (234 distinct). Preserve whole180 RED and all H4/V acceptance debt.
'''
assert 'residual architecture source review CLOSED' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *pins, 'docs/HANDOFF.md'], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {*pins, 'docs/HANDOFF.md'}
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = out / 'commit-message.txt'
message.write_text('test(architecture): narrow typed model and existing stream checks\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, pin in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
record = {'head': head, 'files_sha256': pins, 'reviews_closed': True, 'native_pending': True}
(out / 'source-commit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
