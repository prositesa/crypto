"""Read-only partial H4 catalogue. No project imports or mutation/test execution."""
from pathlib import Path
import ast
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[5]
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
OUT = Path(__file__).resolve().parent
MANIFEST = SOURCE.parent / 'manifest.json'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

manifest = json.loads(MANIFEST.read_text(encoding='utf8'))
trees = {}
def functions(path):
    if path not in trees:
        text = path.read_text(encoding='utf8')
        trees[path] = (text, {n.name: n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))})
    return trees[path]

rows = []
tables = []
for number in range(9):
    task = f'R{number}'
    relative = f'.cache/p4-impl/{task}/mutations.json' if number < 8 else '.cache/p4-impl/R8/mutation-final/mutations.json'
    table = ROOT / relative
    original = json.loads(table.read_text(encoding='utf8'))
    tables.append({'task': task, 'path': relative, 'sha256': digest(table), 'rows': len(original)})
    log = (ROOT / f'.cache/p4-impl/{task}/mutations.log').read_text(encoding='utf8') if number < 8 else ''
    for index, old in enumerate(original):
        path = SOURCE / old['path']
        body = path.read_text(encoding='utf8')
        historical = next((line for line in log.splitlines() if line.startswith(old['id'] + ' | ')), '')
        failed = re.findall(r'failed: (.*?)(?:;|$)', historical)
        candidates = [*old['tests'], *failed]
        nodes = []
        oracle = []
        for selector in candidates:
            if '::' not in selector:
                continue
            parts = selector.split('::')
            selected_path = SOURCE / parts[0]
            name = parts[-1].split('[')[0]
            if not selected_path.exists():
                continue
            text, names = functions(selected_path)
            if name not in names:
                continue
            node = parts[0] + '::' + name
            if node in nodes:
                continue
            nodes.append(node)
            target = names[name]
            oracle.append({'node': node, 'source_sha256': digest(selected_path), 'line': target.lineno,
                           'assertions': [ast.get_source_segment(text, item) for item in ast.walk(target) if isinstance(item, ast.Assert)],
                           'raises_calls': [ast.get_source_segment(text, item) for item in ast.walk(target) if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == 'raises']})
            if len(nodes) >= 2:
                break
        count = body.count(old['old'])
        rows.append({'id': task + '.' + old['id'],
                     'origin': {'task': task, 'id': old['id'], 'catalogue': relative, 'sha256': digest(table), 'row_index': index},
                     'description': old['edit'], 'requirement': f'Original {task} mutation row; H4 reapplication PLAN.md:1432-1436',
                     'path': old['path'], 'base_sha256': digest(path),
                     'application': {'kind': 'scoped_replace', 'scope': None, 'old': old['old'], 'new': old['new'], 'expected_matches': 1},
                     'tests': old['tests'], 'primary_nodes': nodes, 'target_kind': 'python_module' if path.suffix == '.py' else 'metadata',
                     'status': 'BLOCKED',
                     'disposition': 'PARTIAL PREPARATION ONLY: awaiting exact semantic mapping and manual primary oracle review; not released for execution.',
                     'expected_assertion': {'any_message_contains': []},
                     'preparation': {'original_anchor_matches': count, 'original_replacement_matches': body.count(old['new']) if old['new'] else None,
                                     'historical_row_summary': historical, 'original_row': old, 'oracle_candidates': oracle,
                                     'needs_anchor_mapping': count != 1, 'execution_credit': 0}})

pins = []
for relative, expected in manifest['files'].items():
    path = SOURCE / relative
    actual = digest(path)
    if actual != expected:
        pins.append({'path': relative, 'expected': expected, 'actual': actual})
result = {'schema': 'h4-pack-v1', 'pack_id': 'r0-r8', 'source_head': manifest['head'],
          'source_manifest_sha256': digest(MANIFEST), 'source_archive_sha256': manifest['archive_sha256'],
          'status': 'PARTIAL_CATALOGUE_PRESERVED_EXECUTION_NOT_RELEASED', 'source_files': len(manifest['files']),
          'source_pin_mismatches': pins, 'original_tables': tables, 'mutations': rows,
          'summary': {'rows': len(rows), 'direct_unique_original_anchors': sum(x['preparation']['original_anchor_matches'] == 1 for x in rows),
                      'requires_semantic_anchor_mapping': sum(x['preparation']['original_anchor_matches'] != 1 for x in rows),
                      'named_primary_candidates_missing': [x['id'] for x in rows if not x['primary_nodes']],
                      'r8_authority': 'FINAL27; original18 is superseded and is not a truncation limit', 'fresh_mutant_executions': 0,
                      'baseline_test_executions': 0, 'release': 'HOLD: root prioritised current whole-gate causal closure before completing this mapping.'}}
(OUT / 'catalogue.partial.json').write_text(json.dumps(result, indent=2, ensure_ascii=True) + '\n', encoding='utf8')
print(json.dumps({'status': result['status'], 'summary': result['summary'], 'source_pin_mismatches': pins}))
