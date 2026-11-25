"""Adopt only the two exactly reviewed diagnostic proposals, with byte custody."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = 'b2dcca8b125512ed1844d5137e17462aa21d1b25'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('causal_observer_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('causal_observer_commit', C / '_wf/codex-01a20b61/checked_commit.py')
manifest = json.loads(Path(sys.argv[1]).read_text())
head = g.git(R, 'rev-parse', 'HEAD')
assert manifest['base'] == BASE and manifest['before'] == head
assert manifest['root_semantic_review'] == 'ACCEPTED_EXACT_TWO_CACHE_PACKETS'
assert not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, head, '--', '.', ':(exclude)docs/**')
assert manifest['independent_review'] == 'PENDING_EXACT_ADOPTED_SOURCE_BEFORE_RUNTIME'
assert {row['path'] for row in manifest['paths']} == {
    'tests/unit/service/test_native_paper_fill_protection.py',
    'tests/unit/store/test_primary_observed_source_after_own_full.py',
}
checks = []
held_calls = ('create_task', 'sleep', 'monotonic_ns', 'utc_ns', 'call_later', 'execute', 'query')
for row in manifest['paths']:
    target = R / row['path']
    before = target.read_bytes()
    candidate = Path(row['candidate']).read_bytes()
    patch = Path(row['patch']).read_bytes()
    assert sha(before) == row['base_sha256']
    assert before == g.runner(['git', '-C', str(R), 'show', BASE + ':' + row['path']]).stdout
    assert sha(candidate) == row['sha256'] and sha(patch) == row['patch_sha256']
    old_tree, new_tree = ast.parse(before), ast.parse(candidate)
    def defs(tree):
        return {node.name: node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    old, new = defs(old_tree), defs(new_tree)
    assert old.keys() <= new.keys()
    assert [name for name in old if ast.dump(old[name]) != ast.dump(new[name])] == [row['changed_existing_definition']]
    assert Counter(ast.dump(node) for node in ast.walk(old_tree) if isinstance(node, ast.Assert)) == Counter(ast.dump(node) for node in ast.walk(new_tree) if isinstance(node, ast.Assert))
    def calls(tree, name):
        return sum(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == name for node in ast.walk(tree))
    for name in held_calls:
        assert calls(old_tree, name) == calls(new_tree, name), (row['path'], name)
    g.runner(['git', '-C', str(R), 'apply', '--check', row['patch']])
    checks.append({key: row[key] for key in ('path', 'sha256', 'base_sha256', 'patch_sha256', 'changed_existing_definition')})

area = A / 'causal-observers-20261125'
area.mkdir(exist_ok=False)
ack = {
    'base': BASE, 'before': head, 'paths': checks,
    'root_claim': 'Root01a20925/NAJI existing Phase5 source lease',
    'source_ACK': 'P5-CAUSAL-OBSERVERS-20261125',
    'product_source_unchanged': True, 'phase_acceptance': False,
    'runtime_authorized_after_actual_static_and_source_review_only': True,
    'independent_review': manifest['independent_review'],
}
(area / 'source-ack-before-write.json').write_text(json.dumps(ack, indent=2) + '\n')
(area / 'manifest.json').write_bytes(Path(sys.argv[1]).read_bytes())
for row in manifest['paths']:
    stem = Path(row['path']).stem
    target = R / row['path']
    (area / (stem + '.before.py')).write_bytes(target.read_bytes())
    raw = Path(row['candidate']).read_bytes()
    (area / (stem + '.candidate.py')).write_bytes(raw)
    (area / (stem + '.patch')).write_bytes(Path(row['patch']).read_bytes())
    target.write_bytes(raw)
    g.runner(['git', '-C', str(R), 'apply', '--reverse', '--check', row['patch']])
assert not g.git(R, 'diff', '--name-only', BASE, '--', 'src', 'scripts')
message = manifest['handoff_message']
for file, prefixes in (
    ('docs/HANDOFF.md', ('- **Current P5 source:**', '| Phase5 full closure |', '| P5-FILL-PROTECTION-20261124 |', '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |', '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |')),
    ('docs/evidence/phase-5/report.md', ('Current checkpoint (2026-11-24):',)),
):
    path = R / file
    lines = path.read_text().splitlines(keepends=True)
    for prefix in prefixes:
        index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        lines[index] = prefix + (' Root Codex01a20925 / NAJI | ' + message + ' |\n' if prefix.startswith('|') else ' ' + message + '\n')
    path.write_text(''.join(lines), newline='\n')
ledger = R / 'docs/spec/mistakes-ledger.md'
ledger.write_text(ledger.read_text() + '\n\n' + manifest['ledger_entry'] + '\n', newline='\n')
files = [row['path'] for row in manifest['paths']] + ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'test: measure actual P5 refusal facts and synchronous CPU causes', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
actual = g.git(R, 'rev-parse', 'HEAD')
ack.update(head=actual, clean=not bool(g.git(R, 'status', '--porcelain')))
(area / 'source-proof.json').write_text(json.dumps(ack, indent=2) + '\n')
path = A / 'current-v7.json'
value = json.loads(path.read_text())
value.update(p5_root_head=actual, p5_current_root_code_head=actual, p5_causal_observer_union=ack, p5_live_runtime_jobs=0, updated_utc=datetime.now(timezone.utc).isoformat(), next='One actual frozen static and SAME actual source review, then changed directed NEW4/x86/test3 with real load. All18/fullgates/merge/release/deployOPEN.')
path.write_text(json.dumps(value, indent=2) + '\n')
(C / '.cache/p5-closure-20261123/adopt_causal_observers_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head': actual, 'product_source': BASE, 'phase_acceptance': False}))
