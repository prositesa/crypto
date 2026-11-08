from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
canonical = (q / 'AGENTS_CANONICAL_4949.md').read_text(encoding='utf-8')
supplier = (q / 'AGENTS_STAGE3.md').read_text(encoding='utf-8')
retained = []
for num, end in ((15, 16), (16, 17), (17, 44)):
    start = supplier.index(f'  ({num}) ')
    stop = supplier.index(f'  ({end}) ', start)
    paragraph = supplier[start:stop].rstrip('\n')
    # These historical branch numbers already name different canonical rules.
    retained.append('  ' + paragraph.split(') ', 1)[1])
addition = '\n  Retained measured fixture lessons from the reviewed dependency (formerly branch15-17):\n' + '\n'.join(retained) + '\n'
assert all(text not in canonical for text in retained)
anchor = '- Live coordination between assistants '
where = canonical.index(anchor)
agents = canonical[:where] + addition + canonical[where:]
assert agents.replace(addition, '', 1) == canonical
for num in (60, 61, 62):
    assert agents.count(f'  ({num}) ') == 1
(w / 'AGENTS.md').write_text(agents, encoding='utf-8', newline='')

canon = (q / 'HANDOFF_CANONICAL_4949.md').read_text(encoding='utf-8')
ours = (q / 'HANDOFF_STAGE2.md').read_text(encoding='utf-8')
theirs = (q / 'HANDOFF_STAGE3.md').read_text(encoding='utf-8')
key = lambda line: line.split('**')[1]
current = {key(line): line for line in canon.splitlines() if line.startswith('- **')}
extras = []
for text in (ours, theirs):
    for line in text.splitlines():
        if line.startswith('- **') and key(line) not in current:
            extras.append(line)
            current[key(line)] = line
assert len(extras) == 3
canon = canon.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + '\n\n'.join(extras) + '\n', 1)
row136 = next(line for line in ours.splitlines() if line.startswith('| TRAIN7 PR136 container context union repair |'))
row142 = next(line for line in theirs.splitlines() if line.startswith('| TRAIN7 inherited PR142 RED repair |'))
summary = next(line for line in theirs.splitlines() if line.startswith('- E11:'))
lines = []
counts = [0, 0]
for line in canon.splitlines(keepends=True):
    if line.startswith('| TRAIN7 PR136 container context union repair |'):
        lines.append(row136 + '\n')
        counts[0] += 1
    elif line.startswith('| TRAIN7 inherited PR142 RED repair |'):
        lines.append(row142 + '\n')
        counts[1] += 1
    else:
        lines.append(line)
assert counts == [1, 1]
merged = ''.join(lines)
if summary not in merged:
    merged = merged.replace('## ملخص للمستخدم (Arabic summary for the user)\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary + '\n', 1)
for text in (ours, theirs):
    for line in text.splitlines():
        if line.startswith('ANSWER ') and ('canonical4949 releaseREAD' in line or 'Actual40PASS/sourcec7dc clean unchanged/CID0' in line) and line not in merged:
            merged = merged.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
board_keys = lambda text: {line.split('|')[1].strip() for line in text.splitlines() if line.startswith('|') and len(line.split('|')) >= 4}
assert board_keys(ours) <= board_keys(merged) and board_keys(theirs) <= board_keys(merged)
assert not any(marker in merged for marker in ('<<<<<<< ', '>>>>>>> '))
(w / 'docs/HANDOFF.md').write_text(merged, encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'AGENTS.md', 'docs/HANDOFF.md'], check=True)
assert not subprocess.check_output(['git', '-C', str(w), 'diff', '--name-only', '--diff-filter=U'], encoding='utf-8').strip()
resolution = {
    'status': 'EXPECTED_METADATA_CONFLICTS_RESOLVED_SOURCE_UNCHANGED',
    'source_conflicts': [],
    'AGENTS': 'Canonical4949 exact outside additive3 retained unnumbered sourcefixture lessons; canonical60/61/62 exact, branchold9 fixed3h limit superseded by canonical general actualtimelimit. ALLoriginal stagebytes archived.',
    'HANDOFF': 'Canonicalcurrent table/Now baseline has all board keys onbothsides. Preserve all3 unique branchNow entries inclClaude01:20; override only136 ownpremergeclaim and142 exact40PASS reviewedresult; add currentE11summary and2owncoordinationanswers. Sole differing old EXTERNAL-COMPONENTS Now title uses currentcanonical scope; fulloldside archived, research unchanged.',
    'extra_now_titles': [key(line) for line in extras],
    'sha256': {path: hashlib.sha256((w / path).read_bytes()).hexdigest() for path in ('AGENTS.md', 'docs/HANDOFF.md')},
    'not_claimed': 'No product conflict, new performancefix, native/fullphase/mergeACK or source acceptance from metadata resolution.',
}
(q / 'METADATA_CONFLICT_RESOLUTION_E11.json').write_text(json.dumps(resolution, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(resolution, ensure_ascii=False, indent=2))
