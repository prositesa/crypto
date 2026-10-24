"""Read-only historical H4 / KR12 static impact inventory, never a replay or acceptance."""
from __future__ import annotations

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
H4 = CACHE / 'h4-execution'
HERE = Path(__file__).parent
REVISION = sys.argv[1] if len(sys.argv) > 1 else 'r4'
assert REVISION in {'r4', 'r5'}
TAG = 'provisional-r4' if REVISION == 'r4' else 'frozen13-r5'
RECEIPT = CACHE / f'kr12-implementation/api-{REVISION}/receipt.json'
OVERLAY = RECEIPT.parent / 'source'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')

parsed = {}
def source(path):
    key = str(path)
    if key not in parsed:
        text = path.read_text(encoding='utf-8')
        tree = ast.parse(text)
        nodes = {}
        def walk(body, prefix=''):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + node.name
                    nodes[name] = node
                    walk(node.body, name + '.')
        walk(tree.body)
        parsed[key] = (text, tree, nodes)
    return parsed[key]

def ast_value(node):
    return ast.dump(node, include_attributes=False) if node is not None else None

def module_delta(old, new):
    a, b = source(old), source(new)
    changed = sorted(name for name in a[2] if ast_value(a[2][name]) != ast_value(b[2].get(name)))
    added = sorted(set(b[2]) - set(a[2]))
    removed = sorted(set(a[2]) - set(b[2]))
    def imports(tree):
        return [ast_value(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    return {'base_sha256': digest(old), 'reviewed_snapshot_sha256': digest(new), 'changed_declarations': changed,
            'added_declarations': added, 'removed_declarations': removed,
            'top_level_imports_changed': imports(a[1]) != imports(b[1]),
            'unchanged_declaration_count': sum(ast_value(n) == ast_value(b[2].get(k)) for k, n in a[2].items())}

ledger_path = H4 / 'acceptance/first991.json'
ledger = read(ledger_path)
pins = read(RECEIPT)['pins']
assert len(ledger['kill_table']) == ledger['total_accepted'] == 991
assert all(digest(OVERLAY / p) == h for p, h in pins.items())
bundles, results, deltas, selectors = {}, {}, {}, {}
issues, rows = [], []

def target_specs(row):
    if row.get('targets'):
        return row['targets']
    return [{k: row[k] for k in ('path', 'base_sha256', 'mutant_sha256') if k in row}]

def signatures(row):
    return sorted((t.get('path'), t.get('mutant_sha256', t.get('candidate_mutant_sha256'))) for t in target_specs(row))

def get_delta(old_root, rel):
    key = str(old_root) + '|' + rel
    if key not in deltas:
        deltas[key] = module_delta(old_root / rel, OVERLAY / rel)
        deltas[key]['path'] = rel
        deltas[key]['old_source'] = str(old_root)
    return key

def selector_info(old_root, selector):
    key = str(old_root) + '|' + selector
    if key in selectors:
        return key
    parts = selector.split('::')
    rel = parts[0]
    qualified = '.'.join(re.sub(r'\[.*$', '', p) for p in parts[1:])
    path = old_root / rel
    item = {'selector': selector, 'old_source': str(old_root), 'path': rel, 'qualified_name': qualified}
    if path.exists() and path.suffix == '.py':
        text, _, nodes = source(path)
        node = nodes.get(qualified)
        item['old_file_sha256'] = digest(path)
        item['named_oracle_resolved'] = node is not None
        if node:
            item['oracle_AST_sha256'] = hashlib.sha256(ast_value(node).encode()).hexdigest()
            item['lines'] = [node.lineno, node.end_lineno]
            calls = set()
            strings, update_keys = set(), set()
            for value in ast.walk(node):
                if isinstance(value, ast.Call):
                    if isinstance(value.func, ast.Name): calls.add(value.func.id)
                    elif isinstance(value.func, ast.Attribute): calls.add(ast.unparse(value.func))
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    if re.search(r'kraken|settlement|\bUSD\b|\bUSDT\b|accounts|reference_flow', value.value, re.I):
                        strings.add(value.value[:240])
                if isinstance(value, ast.Dict):
                    for k in value.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, str): update_keys.add(k.value)
            item['direct_fixture_and_API_calls'] = sorted(calls)
            item['literal_branch_clues_not_runtime_values'] = sorted(strings)
            item['literal_dict_keys_not_runtime_values'] = sorted(update_keys)
            item['actual_fixture_value_capture'] = 'Historical harness proves native origins/profile and assertions, but does not serialize arbitrary RiskInputs or record per-branch coverage. Read named fixture call graph before no-Kraken reuse; no literal token is not absence proof.'
            if rel in pins:
                new_node = source(OVERLAY / rel)[2].get(qualified)
                item['reviewed_snapshot_named_oracle_AST_exact'] = ast_value(node) == ast_value(new_node)
            else:
                item['reviewed_snapshot_named_oracle_AST_exact'] = None
                item['final_manifest_action'] = 'Outside13 claimed KR12 paths: compare final integrated manifest to historical source before asserting unchanged.'
    else:
        item['named_oracle_resolved'] = False
    selectors[key] = item
    return key

for accepted in ledger['kill_table']:
    native_log = Path(accepted['native_log'])
    run_dir = native_log.parent
    label = run_dir.name
    bundle_dir = H4 / 'bundles' / label
    if label not in bundles:
        bp, cp = bundle_dir / 'bundle.json', bundle_dir / 'catalogue.json'
        if not bp.exists() or not cp.exists():
            issues.append({'id': accepted['id'], 'issue': 'missing_direct_bundle', 'label': label})
            rows.append({'id': accepted['id'], 'status': 'METADATA_LINK_REVIEW', 'label': label})
            continue
        bundles[label] = (read(bp), read(cp), digest(bp), digest(cp))
        rp = run_dir / 'results.json'
        results[label] = read(rp) if rp.exists() else None
    bundle, catalogue, bundle_sha, catalogue_sha = bundles[label]
    old_root = Path(bundle['source'])
    candidates = [r for r in catalogue['mutations'] if r.get('id') == accepted['id']]
    match = 'id'
    if not candidates:
        candidates = [r for r in catalogue['mutations'] if signatures(r) == signatures(accepted)]
        match = 'complete_target_signature'
    if len(candidates) != 1:
        issues.append({'id': accepted['id'], 'issue': 'catalogue_row_resolution', 'matches': len(candidates), 'label': label})
        rows.append({'id': accepted['id'], 'status': 'METADATA_LINK_REVIEW', 'label': label})
        continue
    mutation = candidates[0]
    item = {'id': accepted['id'], 'native_pack': label, 'historical_source': str(old_root),
            'bundle_sha256': bundle_sha, 'catalogue_sha256': catalogue_sha,
            'catalogue_match': match, 'catalogue_id': mutation['id'], 'targets': [],
            'native_log': str(native_log), 'primary_nodes': accepted.get('primary_nodes', mutation.get('primary_nodes', []))}
    primary = item['primary_nodes']
    if isinstance(primary, dict): primary = list(primary)
    item['oracle_records'] = [selector_info(old_root, s) for s in primary]
    targets = mutation.get('targets') or [mutation]
    for target in targets:
        rel = target['path']
        application = target.get('application', {})
        spec = {'path': rel, 'application': application, 'within_declared_13_KR12_paths': rel in pins}
        if rel in pins and (old_root / rel).exists():
            delta_key = get_delta(old_root, rel)
            spec['module_delta_record'] = delta_key
            scope = application.get('scope')
            spec['declared_scope'] = scope
            if scope:
                old_node = source(old_root / rel)[2].get(scope)
                new_node = source(OVERLAY / rel)[2].get(scope)
                spec['scoped_producer_AST_exact'] = old_node is not None and ast_value(old_node) == ast_value(new_node)
                spec['scope_found_original'] = old_node is not None
                spec['scope_found_snapshot'] = new_node is not None
            else:
                old_text = source(old_root / rel)[0]
                anchor = application.get('old')
                occurrences = [m.start() for m in re.finditer(re.escape(anchor), old_text)] if isinstance(anchor, str) and anchor else []
                spec['whole_file_anchor_count_original'] = len(occurrences)
                if len(occurrences) == 1:
                    line = old_text[:occurrences[0]].count('\n') + 1
                    scopes = [(n.end_lineno - n.lineno, k) for k, n in source(old_root / rel)[2].items() if n.lineno <= line <= n.end_lineno]
                    if scopes:
                        scope = min(scopes)[1]
                        spec['inferred_anchor_scope'] = scope
                        spec['scoped_producer_AST_exact'] = ast_value(source(old_root / rel)[2][scope]) == ast_value(source(OVERLAY / rel)[2].get(scope))
        else:
            spec['final_manifest_action'] = 'Not changed by declared13 KR12 source delta; confirm exact path pin on final integrated archive. Other loaded changed dependencies still need branch review.'
        item['targets'].append(spec)
    raw = results.get(label)
    raw_matches = [r for r in raw.get('results', []) if r.get('id') == mutation['id']] if raw else []
    if len(raw_matches) == 1:
        trial = raw_matches[0]
        baseline_key = trial.get('baseline')
        baseline = raw.get('baselines', {}).get(baseline_key, {}) if isinstance(baseline_key, str) else {}
        proof = baseline.get('proof', {})
        origins = proof.get('module_origins', {})
        item['historical_baseline'] = {'key': baseline_key, 'status': baseline.get('status'),
            'log': baseline.get('log'), 'proof_profile': proof.get('profile'),
            'collected_nodeids': proof.get('collected_nodeids'),
            'loaded_KR12_delta_modules_not_call_coverage': {m: v for m, v in origins.items() if v.get('path', '').removeprefix('/work/') in pins},
            'fixture_values_not_serialized': True}
    item['disposition'] = 'PENDING_FINAL13_PINS_AND_SEMANTIC_REBIND_NOT_REPLAY_AUTHORIZATION'
    rows.append(item)

summary = {'status': f'PREPARED_{REVISION.upper()}_STATIC_OVERLAP_NO_ACCEPTANCE',
    'accepted_historical_ledger': str(ledger_path), 'first991_sha256': digest(ledger_path),
    'historical_rows': len(rows), 'reviewed_overlay_receipt': str(RECEIPT), 'overlay_receipt_sha256': digest(RECEIPT),
    'final13_pins_pending': REVISION == 'r4', 'full_final_integrated_manifest_pending': True, 'all_declared13_pins_checked': True,
    'native_packs': sorted(bundles), 'metadata_issues': issues,
    'targets_in_declared_KR12_paths': sum(t.get('within_declared_13_KR12_paths', False) for r in rows for t in r.get('targets', [])),
    'scoped_target_AST_exact': sum(t.get('scoped_producer_AST_exact') is True for r in rows for t in r.get('targets', [])),
    'scoped_target_AST_changed': sum(t.get('scoped_producer_AST_exact') is False for r in rows for t in r.get('targets', [])),
    'target_path_counts': dict(Counter(t['path'] for r in rows for t in r.get('targets', []))),
    'oracle_records': len(selectors), 'delta_module_records': len(deltas),
    'explicit_rebind_requirements': [
      'Do not overwrite historical acceptance or relabel it as execution on final KR12 source.',
      'For changed producer scopes inspect changed branches and original named fixture inputs; unchanged target function alone does not prove unchanged dependency behavior.',
      'Loaded module origins show import/identity, not branch execution. Historical arbitrary RiskInputs were not serialized; named fixture graph must provide venue/settlement/optionalNone conditions.',
      'Append-only old test oracle ASTs, optional None exclude_if serialization, default NavLedger.flow serialization and no-Kraken policy/input/verdict hash invariance require explicit per-delta reasoning.',
      'Unchanged producer/oracle/dependency-condition proofs may be reused; exact affected functions/branches need only focused causal witnesses after root release, never a blanket991 replay.',
      'Unified gate baseline proves current functional compatibility but cannot itself prove historical mutant kill causality.',
    ],
    'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'source_or_old_receipt_writes': 0}}
HERE.mkdir(parents=True, exist_ok=True)
dump(HERE / f'rows-{TAG}.json', rows)
dump(HERE / f'module-deltas-{TAG}.json', deltas)
dump(HERE / f'named-oracles-{TAG}.json', selectors)
dump(HERE / f'inventory-{TAG}.json', summary)
print(json.dumps({'summary': str(HERE / f'inventory-{TAG}.json'), 'sha256': digest(HERE / f'inventory-{TAG}.json'),
                  'rows': len(rows), 'issues': len(issues), 'overlap_targets': summary['targets_in_declared_KR12_paths'],
                  'scope_exact': summary['scoped_target_AST_exact'], 'scope_changed': summary['scoped_target_AST_changed']}))
