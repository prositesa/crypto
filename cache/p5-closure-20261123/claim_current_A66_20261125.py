from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('claim_A_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('claim_A_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == 'd2ce50a1c88ba8e606ec8488ac9a44c3916f99d7' and not g.git(ROOT, 'status', '--porcelain')
claim = ('ROOT PARALLEL CLAIM P5-CURRENT-ca81e1-A: ONE qualifying full tool-selected '
    'current A66 leg on its own clean detached exactca81 x86 snapshot. Reuse actual '
    'full statice5085d87/current tools/source without replay; original pre-gate scope, '
    'same sourceC0196f7399 and all required selectors held. No prior whole current A66 '
    'runtime pass exists; earlier H3/native-history components are bounded. Root4/global6 '
    'fresh census before prepare/dispatch, official receipt/Gate/archive/cleanup. '
    'Independent Core CACHE prelude proposal continues; no other router target used. '
    'Claim commit then normal sync before preparation/runtime. No whole phase credit.')
path = ROOT / 'docs/HANDOFF.md'
raw = path.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
for prefix in ('- **Current P5 source:**', '| Phase5 full closure |'):
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    if prefix.startswith('|'):
        rows[index] = rows[index].rstrip('\n').removesuffix(' |') + ' ' + claim + ' |\n'
    else:
        rows[index] = rows[index].rstrip('\n') + ' ' + claim + '\n'
assert path.read_bytes() == raw
path.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(ROOT, 'docs: claim current tool-selected A66 qualification alongside protection measurement', ['docs/HANDOFF.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new = g.git(ROOT, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=new, root_latest_sync={'session':72311, 'terminal':True, 'exit':1, 'result':'LOCK_HELD_NO_OVERRIDE'}, p5_current_A66={'label':'P5-CURRENT-ca81e1-A', 'head':'ca81e128c7c1bef6424b0896d84cce84eaa309b0', 'state':'CLAIMED_BEFORE_NORMAL_SYNC', 'phase_acceptance':False})
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('claim_current_A66_20261125.py', 'workflow_current_ca81_A_20261125.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'head':new, 'claim':'CURRENT_A66', 'phase_acceptance':False}))
