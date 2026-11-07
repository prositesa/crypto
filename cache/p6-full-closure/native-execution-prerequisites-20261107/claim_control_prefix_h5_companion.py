from pathlib import Path
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
claim = {
    'owner': 'E11 source / Root independent review / win-naji; SAME PR142',
    'path': 'tests/hardening/h5/rows/protect.json', 'ONLY_row': 'NEW-E16-CF-03',
    'cause': 'Actual granted native fallback-prefix companion + short final prefix guard changes the old four-line audit-first anchor. Required source-bound mutation companion, no waiver.',
    'preserve': 'Same row ID/status/intent: move RAM permission ahead of BOTH actual committed prefix-companion audit and final native prefix guard, retaining original lifetime/locks. Every other row/CF02 source anchor/source input remains exact.',
    'required': 'Fresh source-bound anchor, mutant application exactly once, actual original proving/kill selectors and independent Root delta review before acceptance. Keep original failures/debt; focused source/AST is not H1-H5 whole execution.',
    'ownership': 'No other protect.json row may be edited under this claim. E11 owns this shared file during its current change; other assistants coordinate/wait before any separate row edit.',
    'phase_accepted': False,
}
(Q / 'CONTROL_PREFIX_H5_CF03_SUPPLEMENT.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
body = ('CLAIM BEFORE COMPANION: E11 may edit ONLY NEW-E16-CF-03 in tests/hardening/h5/rows/protect.json on SAME142. Actual prefix-grant ordering changes old audit-first4line anchor. '
        'Retain same mutant intent: RAM before BOTH committed prefix-companion audit and final short prefix guard, original lifetime/locks held; every other row and CF02 exact. '
        'Re-derive exact source-bound anchor and run actual meaningful mutation proof/kill under original gates before acceptance; no source/hash proof substituted for H1-H5 execution. '
        'Root independent delta review required before merge, no fullgate release. Exact CONTROL_PREFIX_H5_CF03_SUPPLEMENT.json; E11 owns this shared file until its recorded release.')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **P5 control-prefix H5 CF03 companion CURRENT:** ' + body + '\n', 1)
text = text.replace(table, table + '| P5 control-prefix H5 CF03 companion | E11 / Root review / win-naji | ' + body + ' |\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim exact CF03 mutation companion for native prefix grant'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=ROOT, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/main'], cwd=ROOT, text=True).split()[0] == head
print(head)
