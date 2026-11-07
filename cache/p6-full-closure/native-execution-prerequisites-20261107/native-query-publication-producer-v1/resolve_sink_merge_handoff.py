import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent / 'evidence-remedy-v2' / 'merge-stages'
q.mkdir(parents=True, exist_ok=False)
stages = {}
for stage in (1, 2, 3):
    data = subprocess.check_output(['git', '-C', str(root), 'show', f':{stage}:docs/HANDOFF.md'])
    (q / f'HANDOFF.stage{stage}.md').write_bytes(data)
    stages[str(stage)] = hashlib.sha256(data).hexdigest()
ours = (q / 'HANDOFF.stage2.md').read_text(encoding='utf-8').splitlines()
incoming = (q / 'HANDOFF.stage3.md').read_text(encoding='utf-8').splitlines()
prefixes = ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |', '- The current pre-move H1-H5 baseline for the QUERY OMS producer')
for prefix in prefixes:
    old = [n for n, line in enumerate(incoming) if line.startswith(prefix)]
    mine = [line for line in ours if line.startswith(prefix)]
    assert len(old) == len(mine) == 1
    incoming[old[0]] = mine[0]
text = '\n'.join(incoming) + '\n'
old = 'Root chose an ordinary coherent merge of P6 after preserving this WIP, not a source transplant.'
assert text.count(old) == 2
text = text.replace(old, 'The ordinary coherent P6 comparator checkpoint cb7e4d3bd is now integrated after preserving WIP 4c4e7efa2. Only HANDOFF conflicted; all three stages are saved. Current combined static and input checks are next; this is no native or phase acceptance.')
(root / 'docs/HANDOFF.md').write_text(text, encoding='utf-8', newline='\n')
(q / 'INDEX.json').write_text(json.dumps({'parents': ['4c4e7efa2', 'cb7e4d3bd9f64a97966384da4f95b3307bfdbc4d'], 'stage_sha256': stages, 'resolution': 'P6 current other owners plus E11 current QUERY Now/row/summary; no product conflict'}, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(root), 'add', '--', 'docs/HANDOFF.md'], check=True)
