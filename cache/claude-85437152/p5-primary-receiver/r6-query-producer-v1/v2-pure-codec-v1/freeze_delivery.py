"""Freeze exact cache-only delivery; no source execution or Git mutation."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

E = Path(__file__).parent
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
names = ['src/trader/store/repos/paper_risk.py', 'tests/unit/store/test_paper_primary_effect_completion_v2.py']
original = (E / 'original' / names[0]).read_bytes()
candidate = (E / 'candidate' / names[0]).read_bytes()
assert original == (W / names[0]).read_bytes()
assert not (W / names[1]).exists()
marker = b'# R6 section 3.7 completion DATA.'
end = b'type _PrimaryEffectReplayEntry = tuple['
start = candidate.index(marker)
tail = candidate.index(end, start)
without = candidate[:start] + candidate[tail:]
assert without == original, 'The tracked source must be preserved byte for byte around one insertion'
old_nodes = [n for n in ast.parse(original).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
nodes = {n.name: n for n in ast.parse(candidate).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert all(ast.dump(n) == ast.dump(nodes[n.name]) for n in old_nodes)
pins = {name: hashlib.sha256((E / 'candidate' / name).read_bytes()).hexdigest() for name in names}
delivery = E / 'delivery'
assert not delivery.exists()
for name in names:
    target = delivery / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((E / 'candidate' / name).read_bytes())
patch = ''.join(difflib.unified_diff(original.decode('utf-8').splitlines(keepends=True), candidate.decode('utf-8').splitlines(keepends=True), fromfile='a/' + names[0], tofile='b/' + names[0]))
patch += ''.join(difflib.unified_diff([], (E / 'candidate' / names[1]).read_text(encoding='utf-8').splitlines(keepends=True), fromfile='/dev/null', tofile='b/' + names[1]))
(E / 'V2_PURE_CANDIDATE.patch').write_text(patch, encoding='utf-8', newline='\n')
authority = {
    'design': str(R / '.cache/claude-85437152/p5-primary-receiver/STAGE2_DESIGN_R6.md'),
    'decision': str(R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/ROOT_R6_IMPLEMENTATION_DECISIONS.json'),
}
manifest = {
    'owner': '/root/recovery_source', 'source_base': '23c7354e9aed8547376d2cb6bc307b1b10efb934',
    'claim': '23c / main aee17 Root-owned continuation', 'status': 'PURE_DATA_CANDIDATE_NOT_PHASE_ACCEPTANCE',
    'paths': pins, 'original_sha256': hashlib.sha256(original).hexdigest(),
    'insert_only_old_bytes_exact': True, 'original_top_level_ast_exact': len(old_nodes),
    'patch_sha256': hashlib.sha256((E / 'V2_PURE_CANDIDATE.patch').read_bytes()).hexdigest(),
    'authority': {key: {'path': value, 'sha256': hashlib.sha256(Path(value).read_bytes()).hexdigest()} for key, value in authority.items()},
    'runtime': 'UNRUN-PENDING-LINUX', 'physical_changes': False,
    'integration_debt': ['original same-FULL V2 writer hook', 'V1/V2 replay routing and cross-version uniqueness', 'original PROTECT_FILL checkpoint checker and same-FULL hook', 'genuine Linux Writer/recovery controls', 'UNKNOWN reservation reconciliation and S9 original witness', 'full phase acceptance gates/review/merge/deployment'],
}
(E / 'DELIVERY_MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'manifest_sha256': hashlib.sha256((E / 'DELIVERY_MANIFEST.json').read_bytes()).hexdigest(), 'paths': pins, 'insert_only_old_bytes_exact': True}))
