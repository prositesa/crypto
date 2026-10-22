"""Read-only final-source delta from the already-read v5 raw/math/time candidate."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

here = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()
bundle = json.loads((here / 'candidate-bundle-source20-test21-pinned.json').read_bytes())
assert sha((here / 'candidate-bundle-source20-test21-pinned.json').read_bytes()) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
out = here / 'root-source20-delta-since-v5'
out.mkdir(exist_ok=False)

def functions(tree):
    found = {}
    def visit(node, prefix):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = prefix + (node.name,)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found['.'.join(prefix)] = ast.dump(node, include_attributes=False)
        for child in ast.iter_child_nodes(node):
            visit(child, prefix)
    visit(tree, ())
    return found

rows = []
for name, pin in bundle['paths'].items():
    if not name.startswith('src/'):
        continue
    before, final = (here / 'candidates-v5' / name).read_bytes(), (here / 'candidates-v21' / name).read_bytes()
    assert sha(final) == pin['candidate_sha256']
    old_functions, new_functions = functions(ast.parse(before)), functions(ast.parse(final))
    changed = [key for key in old_functions if old_functions[key] != new_functions.get(key)]
    added = [key for key in new_functions if key not in old_functions]
    filename = name.replace('/', '__') + '.diff'
    raw = ''.join(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True),
        final.decode('utf-8').splitlines(keepends=True), fromfile='v5/' + name, tofile='source20/' + name)).encode()
    (out / filename).write_bytes(raw)
    rows.append({'path': name, 'before_sha256': sha(before), 'final_sha256': sha(final),
        'raw_exact_v5': before == final, 'changed_functions': changed, 'added_functions': added,
        'diff': filename, 'diff_bytes': len(raw), 'diff_sha256': sha(raw)})
(out / 'index.json').write_text(json.dumps({'source_delta_only': True, 'rows': rows,
    'scope': 'Read-only source comparison, no runtime/adoption/source authority clearance. Earlier v5 limited raw/math/time read remains limited; full final authority delta review and all final tests/raw still required.'}, indent=2) + '\n')
print(json.dumps(rows, indent=2))
