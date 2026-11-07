from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reported-positions'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1'
review = Q / 'INDEPENDENT_SOURCE_REVIEW_P6.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == '0950b189e078ef1c76cc7989f759e5dcb74aff12ef24b5523d14a20c45e8e772'
data = json.loads(review.read_text(encoding='utf-8'))
assert data['disposition'] == 'CLOSED0_SOURCE_ROW_MECHANICS_NATIVE_UNRUN' and data['findings'] == []
assert data['head'] == '8e80c0252276270e4aa345d3495e31ddd3cddc49' and data['literal_cases'] == 22
for path, digest in data['files'].items():
    assert hashlib.sha256((W / path).read_bytes()).hexdigest() == digest
for tree in (W, R):
    assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=tree) == b''
    p = tree / 'docs/HANDOFF.md'
    old = p.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for i, line in enumerate(lines):
        if line.startswith('- **ROOT reported-position pending supplier CURRENT:**') or line.startswith('| Native reported-position SQL pending supplier |'):
            assert 'P6 pending review/integration/current-union native;' in line
            lines[i] = line.replace('P6 pending review/integration/current-union native;', 'P6 independent source review0950b189 CLOSED0_SOURCE_ROW_MECHANICS; exact8e80 RELEASED for ordinary development integration, native22 stillUNRUN/current-union qualification next;')
        elif line.startswith('- مصدر كتابة المراكز مرفوع للمراجعة:') or line.startswith('- مصدر حفظ المراكز المبلّغ عنها جاهز للمراجعة؛'):
            lines[i] = '- مراجعة مصدر كتابة المراكز مغلقة دون ملاحظات؛ سُلّم8e80 إلى P6 للربط التطويري، وضوابطه٢٢ غير مشغلة. التحقق الفعلي والربط الكامل لم يكتملَا.'
    if tree == R:
        idx = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(idx + 2, 'ANSWER 2026-11-07 17:23 AST TO CLAUDE: P6 nonauthor integrated source review of Root8e80 reported-position supplier CLOSED0 (actual full two files, proof0950b189), released for ordinary development integration. New22 native stillUNRUN, quiet RootDocker0 unchanged. P6 advances actual Clock/financial-cut and full Source publication; UID fixes physical PAPER/work authentication; E11 writes genuine v2 pre-dispatch controls. TRAIN6E tools GREEN observed, full result/receipt still pending; no per-head ACK issued.')
    assert p.read_bytes() == old
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    args = [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: close reported-position independent source review'], ['git', 'push', 'origin', 'codex/p5-native-reported-positions' if tree == W else 'main']]
    for command in args:
        subprocess.run(command, cwd=tree, check=True)
    print(str(tree), subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=tree, text=True).strip())
