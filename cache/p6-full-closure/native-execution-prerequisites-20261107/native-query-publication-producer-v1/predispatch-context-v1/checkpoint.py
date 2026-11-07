import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
proof = json.loads((q / 'SOURCE_SCOPE_AND_SELECTOR_PROOF.json').read_text(encoding='utf-8'))
paths = proof['own_exact6']
results = []
for args in (
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', *paths],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--check', *paths],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe', '--strict', *paths],
    ['git', 'diff', '--check'],
):
    run = subprocess.run(args, cwd=root, capture_output=True, text=True, encoding='utf-8')
    results.append({'command': args, 'exit': run.returncode, 'stdout': run.stdout, 'stderr': run.stderr})
    (q / 'WHOLE6_STATICS.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    if run.returncode:
        raise SystemExit(run.returncode)
current = ('E11 has authored the Root-frozen pre-dispatch context prerequisite in the exact six leased files. '
           'Ordinary merge ba7a4a447 retains UID b626 and all HANDOFF conflict stages. '
           'Native plans use the same verified actor-book projection, original reader and exchange-time owner. '
           'The once-only same-Task context retains actual position and fills results, original request windows, '
           'receptions and complete result hashes. Genuine UNKNOWN/None configuration remains DATA unchanged. '
           'Closed origin v2 carries the closed12 context into the original SAME TX1 and native history; '
           'v1 exact6 and legacy None remain unchanged. Machine staging requires the actual records-owned '
           'opaque registration and retains it through physical retirement. Whole six-file Ruff, format and '
           'strict mypy pass. Source inverse preserves every readonly projection/staged/factory/reader node '
           'and all222 mutation anchors exactly once. New28 literal controls plus one affected existing '
           'native TX1/origin case are authored and UNRUN. DATA transport tests do not prove native peer '
           'custody, installed factory, Clock epoch or ABSENT authority. Evidence: '
           'native-query-publication-producer-v1/predispatch-context-v1. Next: freeze this committed source '
           'for Root integrated review; keep all native held during TRAIN6F. Historical d7 source18 and '
           'facd17 remain UNRUN; d6dc1325 remains pre-move evidence only. Actual ABSENT selection, exact '
           'stored-cursor collector, quarantine/pending consumer, full Source and phase acceptance remain open.')
hf = root / 'docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
lines = text.splitlines()
counts = [0, 0, 0]
for i, line in enumerate(lines):
    if line.startswith('- **ROOT/E11 native QUERY producer CURRENT:**'):
        lines[i] = '- **ROOT/E11 native QUERY producer CURRENT:** ' + current
        counts[0] += 1
    elif line.startswith('| Native QUERY order/fill pending producer |'):
        lines[i] = '| Native QUERY order/fill pending producer | E11 author / Root coordinator / P6 consumer / win-naji | ' + current + ' |'
        counts[1] += 1
    elif line.startswith('- QUERY OMS:'):
        lines[i] = '- QUERY OMS: ' + current
        counts[2] += 1
assert counts == [1, 1, 1], counts
hf.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
subprocess.run(['git', 'diff', '--check'], cwd=root, check=True)
for p, sha in proof['files'].items():
    assert hashlib.sha256((root / p).read_bytes()).hexdigest() == sha, p
subprocess.run(['git', 'add', '--', *paths, 'docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git', 'commit', '-m', 'Add native pre-dispatch read context and preserve v1 origins'], cwd=root, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=root, check=True)
print('Source checkpoint committed and pushed; native remains UNRUN')
