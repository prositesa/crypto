"""Cache-only source assembly and immutable original-node/byte checks; no imports."""
from pathlib import Path
import ast
import hashlib
import json

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
name = 'src/trader/store/repos/paper_risk.py'
original = (E / 'original' / name).read_bytes()
assert hashlib.sha256(original).hexdigest() == '22f20d3fe3ef1d53516f4386e451bdcd3c5ba9e2adc8b4563a5c50a761da477f'
assert (W / name).read_bytes() == original
source = original.decode('utf-8')
section = (E / 'V2_SECTION.py').read_text(encoding='utf-8')
needle = 'type _PrimaryEffectReplayEntry = tuple['
assert source.count(needle) == 1
candidate = source.replace(needle, section + '\n' + needle)
before = ast.parse(source)
after = ast.parse(candidate)
after_nodes = {n.name: n for n in after.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
preserved = {}
for node in before.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        assert ast.dump(node) == ast.dump(after_nodes[node.name]), node.name
        preserved[node.name] = hashlib.sha256(ast.dump(node).encode('utf-8')).hexdigest()
target = E / 'candidate' / name
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(candidate, encoding='utf-8', newline='\n')
(E / 'ASSEMBLY.json').write_text(json.dumps({'original_sha256': hashlib.sha256(original).hexdigest(), 'candidate_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'preserved_original_nodes': preserved, 'insert_only': True, 'physical_source_changed': False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'candidate': str(target), 'preserved_original_nodes': len(preserved)}))
