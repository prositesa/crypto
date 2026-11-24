"""Keep existing canonical project memory and owned run configuration available."""
from pathlib import Path
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
directory = '.cache/p5-source-reuse-runs-20261124'
names = ('CONTROLS.json', 'B.json', 'NB.json', 'ERROR-358.json', 'monitor-CONTROLS.py', 'monitor-B.py', 'monitor-ERROR-358.py')
target = CANON / directory
target.mkdir(exist_ok=True)
for name in names:
    raw = (ROOT / directory / name).read_bytes()
    path = target / name
    assert not path.exists() or path.read_bytes() == raw
    path.write_bytes(raw)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
before = memory.read_bytes()
key = 'Intentional runtime-failure test cleanup (2026-11-25)'
assert key not in before.decode('utf-8')
note = ('\n\n- ' + key + ': a helper may hide the original test body outcome when '
    'admission.close requires a live runtime that the test deliberately failed and retired. '
    'Capture the original body error before shared finally and preserve ordered body/cleanup '
    'errors; do not infer body success from a secondary lifetime exception. Actual fixed scalar '
    'observation can establish body-complete/accounted/retired before choosing narrowly scoped '
    'expected-cleanup handling. The original helper funding/hub/peer/scripted-cycle completion '
    'remains an obligation. A generic execution STALE_MARKET_DATA can mean a plans.inputs None '
    'branch; measure the actual return location before assuming a market timestamp was stale. '
    'Current sources/results/next actions remain in HANDOFF and canonical current-v7.json.\n')
assert memory.read_bytes() == before
memory.write_bytes(before + note.encode('utf-8'))
(CANON / '.cache/p5-closure-20261123/preserve_source_reuse_context.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'existing_memory_updated':True, 'owned_configs_preserved':len(names)}))
