"""Static source/selector mapping only; no imports or test/mutant execution."""
from pathlib import Path
import ast
from collections import Counter
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
archive = cache / 'linux-archives/P4-H4-ASSEMBLED'
source = archive / 'source'
manifest_path = archive / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
inventory = json.loads((cache / 'h4-inventory/result.json').read_text(encoding='utf-8'))
out = cache / 'h4-execution/packs/root-legacy'
out.mkdir(parents=True, exist_ok=True)
assert not (out / 'mapping-summary.json').exists()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

assert all(sha((source / name).read_bytes()) == pin for name, pin in manifest['files'].items())
assert manifest['head'] == 'b9096e80e6332ed7c37cd08ca5c6979001ea9a80'
parsed = {}
def functions(name):
    if name not in parsed:
        raw = (source / name).read_text(encoding='utf-8')
        tree = ast.parse(raw)
        scopes = {}
        def visit(body, prefix=''):
            for node in body:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    qualified = prefix + node.name
                    start = min([node.lineno, *[decorator.lineno for decorator in node.decorator_list]])
                    scopes[qualified] = (start, node.end_lineno)
                    visit(node.body, qualified + '.')
        visit(tree.body)
        parsed[name] = (raw, scopes)
    return parsed[name]

summaries = []
for task, key in [('R9', 'catalogue'), ('R10', 'catalogue'), ('R11', 'table')]:
    info = inventory[task][key]['file']
    table_path = Path(info['path'])
    table_raw = table_path.read_bytes()
    assert sha(table_raw) == info['sha256']
    table = json.loads(table_raw)
    originals = table['mutants'] if isinstance(table, dict) else table
    rows = []
    for original in originals:
        name = original['path']
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        reasons = []
        scope = original.get('scope') if task == 'R10' else None
        old = original.get('local_old', original.get('old', '')) if scope else original.get('old', '')
        new = original.get('local_new', original.get('new', '')) if scope else original.get('new', '')
        assert isinstance(old, str) and isinstance(new, str)
        raw = ''
        local_matches = 0
        mutant = None
        if name not in manifest['files']:
            reasons.append('target absent from frozen source; semantic remap required')
        else:
            if name.endswith('.py'):
                raw, scopes = functions(name)
            else:
                raw = (source / name).read_text(encoding='utf-8')
                scopes = {}
            selected = raw
            if scope:
                if scope not in scopes:
                    reasons.append('qualified scope absent; semantic remap required')
                    selected = ''
                else:
                    first, last = scopes[scope]
                    lines = raw.splitlines(keepends=True)
                    selected = ''.join(lines[first - 1:last])
            local_matches = selected.count(old) if old else 0
            if local_matches != 1:
                reasons.append(f'exact scoped anchor matches {local_matches}, expected1')
            else:
                changed = selected.replace(old, new, 1)
                if scope:
                    mutant = ''.join(lines[:first - 1]) + changed + ''.join(lines[last:])
                else:
                    mutant = changed
                if mutant == raw:
                    reasons.append('no byte change')
                elif name.endswith('.py'):
                    try:
                        compile(mutant, name, 'exec', dont_inherit=True)
                    except (SyntaxError, ValueError) as error:
                        reasons.append('mutant compile error: ' + type(error).__name__)
        tests = original.get('tests', [])
        assert isinstance(tests, list) and all(isinstance(node, str) for node in tests)
        primary = []
        for selector in tests:
            parts = selector.split('::')
            if parts[0] not in manifest['files']:
                reasons.append('selector source absent: ' + selector)
                continue
            if len(parts) < 2:
                reasons.append('named primary node required for module selector: ' + selector)
                continue
            qualified = '.'.join(part.split('[', 1)[0] for part in parts[1:])
            _, test_scopes = functions(parts[0])
            if qualified not in test_scopes:
                reasons.append('selector definition absent: ' + selector)
            else:
                primary.append(selector)
        if not tests:
            reasons.append('no selectors')
        row = {
            'id': 'H4-' + task + '-' + original['id'],
            'origin': task + ':' + original['id'],
            'description': original.get('description', original.get('edit', original['id'])),
            'requirement': original.get('requirement', task + ' final replay'),
            'path': name, 'base_sha256': manifest['files'].get(name),
            'application': {'kind': 'scoped_replace', 'scope': scope, 'old': old, 'new': new, 'expected_matches': 1},
            'tests': tests, 'namedprimary_nodes': primary,
            'target_kind': 'python_module' if name.endswith('.py') else 'metadata',
            'status': 'BLOCKED' if reasons else 'READY',
            'disposition': '; '.join(reasons) if reasons else 'Static mapping only; baseline, primary-cause review and actual native execution pending',
            'static_anchor_matches': local_matches,
            'candidate_mutant_sha256': sha(mutant.encode('utf-8')) if mutant is not None else None,
            'legacy_table': {'path': str(table_path), 'sha256': info['sha256']},
            'legacy_status': original.get('status', original.get('coverage_status')),
            'fresh_execution_credit': 0,
        }
        rows.append(row)
    record = {'schema': 'h4-pack-v1', 'pack_id': 'root-static-' + task,
              'source_head': manifest['head'], 'source_manifest_sha256': sha(manifest_path.read_bytes()),
              'source_archive_sha256': manifest['archive_sha256'], 'mutations': rows,
              'execution': 'NOT_RUN; root mapping only; not yet released to harness',
              'input_rows_preserved': len(originals), 'legacy_non_mutant_metadata': {k: v for k, v in table.items() if k in {'planning_gaps', 'source_aliases'}} if isinstance(table, dict) else {}}
    path = out / (task + '-static-catalogue.json')
    path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    summaries.append({'task': task, 'rows': len(rows), 'states': dict(Counter(row['status'] for row in rows)),
                      'file': str(path), 'sha256': sha(path.read_bytes()),
                      'blocked': [{'id': row['id'], 'reason': row['disposition']} for row in rows if row['status'] == 'BLOCKED']})
assert all(sha((source / name).read_bytes()) == pin for name, pin in manifest['files'].items())
summary = {'status': 'STATIC_ONLY_NO_EXECUTION_OR_NEW_KILL_CREDIT', 'source_head': manifest['head'], 'source_unchanged': True, 'tables': summaries}
(out / 'mapping-summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': summary['status'], 'tables': [{k: v for k, v in row.items() if k != 'blocked'} for row in summaries]}), flush=True)
