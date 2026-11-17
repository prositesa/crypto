from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
J = E / 'retained-startup-join-v1'
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
F = E / 'proposal/freeze-v1'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout.decode('utf-8').strip()

def write(name, value):
    path = J / name
    assert not path.exists(), name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return sha(path.read_bytes())

old = json.loads((F / 'MANIFEST.json').read_text(encoding='utf-8'))
first = json.loads((J / 'CURRENT_PUBLIC_INPUTS.json').read_text(encoding='utf-8'))
names = sorted(set(old['snapshots20']) | set(first['public_inputs']))
head = git('rev-parse', 'HEAD')
index = {}
for line in git('ls-files', '--stage', '--', *names).splitlines():
    info, name = line.split('\t', 1)
    mode, oid, stage = info.split()
    assert stage == '0' and not oid.startswith('007735'), (name, 'metadata-screen-refusal')
    index[name] = {'mode': mode, 'index_oid': oid}

rows = {}
for name in names:
    if name not in index:
        rows[name] = {'tracked_current': False, 'read': False,
                      'absence_basis': 'Exact git ls-files path metadata only; no stat/read/blob',
                      'frozen_previous': old['snapshots20'].get(name)}
        continue
    raw = (W / name).read_bytes()
    snap = J / 'before/currentP5' / name
    if snap.exists():
        assert snap.read_bytes() == raw, (name, 'previous-selected-byte-drift')
    else:
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_bytes(raw)
    if name in first['public_inputs']:
        assert sha(raw) == first['public_inputs'][name]['sha256']
        assert index[name] == {key: first['public_inputs'][name][key] for key in ('mode', 'index_oid')}
    row = index[name] | {'tracked_current': True, 'sha256': sha(raw), 'bytes': len(raw),
                         'selected_dirty': git('status', '--porcelain', '--untracked-files=no', '--', name)}
    if name in old['snapshots20']:
        previous = old['snapshots20'][name]
        row['frozen_previous'] = previous
        row['current_equals_previous_base'] = previous['base'] is not None and sha(raw) == previous['base']['sha256']
        row['current_equals_previous_target'] = sha(raw) == previous['target']['sha256']
    rows[name] = row

assert git('rev-parse', 'HEAD') == head, 'carrier changed during finite selected read'
source_delta = git('diff', '--name-only', '728eb914894c75f79c0d9c050ecfb8d3e88b5c27', head, '--', *names).splitlines()

old_ast = json.loads((E / 'preflight/PUBLIC_AST_INDEX.json').read_text(encoding='utf-8'))
runtime = 'src/trader/store/runtime.py'
a = {name: row for name, row in old_ast['P5_owner'][runtime].items() if row.get('kind') != 'ClassDef'}
b = first['landmarks'][runtime]
runtime_delta = {
    'old_functions': len(a), 'current_functions': len(b),
    'changed_original_functions': [name for name in a if name in b and a[name]['AST_sha256'] != b[name]['AST_sha256']],
    'removed_original_functions': sorted(a.keys() - b.keys()),
    'new_functions': sorted(b.keys() - a.keys()),
    'unchanged_original_functions': [name for name in a if name in b and a[name]['AST_sha256'] == b[name]['AST_sha256']],
    'note': 'Functions only; class aggregate ASTs excluded. Earlier exploratory INSPECT_JOIN stdout listed missing class aggregates as changes, which was not a source-change finding.'
}

static_meta = json.loads((J / 'metadata-inputs/factory-r16-physical-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json').read_text(encoding='utf-8'))
out = {
    'at': datetime.now(timezone.utc).isoformat(),
    'status': 'READONLY_BOUNDARY_PINS_NO_NEW_TARGET_BYTES',
    'owner_worktree': str(W), 'carrier_HEAD': head, 'carrier_tree': git('rev-parse', 'HEAD^{tree}'),
    'product_source_HEAD': '728eb914894c75f79c0d9c050ecfb8d3e88b5c27',
    'selected_source_delta_728_to_carrier': source_delta,
    'selected_public_paths': rows,
    'Runtime_a130_to_R16_fab734_function_delta': runtime_delta,
    'P5_static_physical2112_metadata_top_keys': sorted(static_meta),
    'physical_old20_conflict_paths': [name for name, row in rows.items() if name in old['snapshots20'] and row['tracked_current'] and not row['current_equals_previous_base']],
    'target_pins': 'UNWRITTEN: this task is PRE_EDIT_PREFLIGHT only; prior frozen target pins are incoming reviewed component, not a composed current target',
    'limits': 'No product imports/exec/tests/static rerun/codepatch/physical source/index/HF/PR/branch/network/native/build/template read. Exact tracked public names only, OID screened before read.'
}
print(json.dumps({'path': str(J/'JOIN_BOUNDARY_INPUTS.json'), 'sha256': write('JOIN_BOUNDARY_INPUTS.json', out), 'selected': len(rows), 'conflicts': out['physical_old20_conflict_paths'], 'Runtime_delta': {k:v for k,v in runtime_delta.items() if k != 'unchanged_original_functions'}, 'static_metadata_keys': sorted(static_meta)}, indent=2))
