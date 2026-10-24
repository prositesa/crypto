"""Bind historical H4 metadata/oracles to the immutable integrated archive, no replay."""
from __future__ import annotations

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
H4 = CACHE / 'h4-execution'
HERE = Path(__file__).parent
ARCHIVE = CACHE / 'linux-archives/P4-INTEGRATED-A70'
FINAL = ARCHIVE / 'source'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def write(path, value): path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
ast_cache = {}
def definitions(path):
    if str(path) not in ast_cache:
        found = {}
        def walk(body, prefix=''):
            for n in body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + n.name
                    found[name] = ast.dump(n, include_attributes=False)
                    walk(n.body, name + '.')
        walk(ast.parse(path.read_text(encoding='utf-8')).body)
        ast_cache[str(path)] = found
    return ast_cache[str(path)]

manifest = read(ARCHIVE / 'manifest.json')
pins = manifest['files']
assert manifest['head'] == 'a70bb5ec662869300df12c7ccb26ac5d44cfc024' and len(pins) == 1278
assert sha(ARCHIVE / 'source.zip') == '7b925bd0cd411d7b7bf248645eecfa1ff4ec245255c0301d44947d96cebd6191'
assert all(sha(FINAL / p) == h for p, h in pins.items())
r5 = read(CACHE / 'kr12-implementation/api-r5/receipt.json')
assert all(pins[p] == h for p, h in r5['pins'].items())
rows = read(HERE / 'rows-frozen13-r5.json')
oracles = read(HERE / 'named-oracles-frozen13-r5.json')
for item in oracles.values():
    rel, qualified = item['path'], item['qualified_name']
    oldroot = Path(item['old_source'])
    item['integrated_file_sha256'] = pins.get(rel)
    if rel in pins and item.get('named_oracle_resolved'):
        before, after = definitions(oldroot / rel).get(qualified), definitions(FINAL / rel).get(qualified)
        item['integrated_named_oracle_AST_exact'] = before is not None and before == after
    else:
        item['integrated_named_oracle_AST_exact'] = False

packs, raw_cache, fixture_groups = {}, {}, {}
for row in rows:
    label = row['native_pack']
    if label not in packs:
        bundle = read(H4 / 'bundles' / label / 'bundle.json')
        original = bundle['source_files']
        changed = sorted(p for p, h in original.items() if pins.get(p) != h)
        added = sorted(set(pins) - set(original))
        packs[label] = {'original_source': bundle['source'], 'original_head': bundle['source_head'],
                        'original_manifest_sha256': bundle['source_manifest_sha256'],
                        'changed_existing_paths': changed, 'added_paths': added,
                        'changed_production_paths': [p for p in changed if p.startswith('src/')],
                        'changed_test_paths': [p for p in changed if p.startswith('tests/')],
                        'missing_original_paths': [p for p in original if p not in pins]}
        raw_cache[label] = read(H4 / 'runs' / label / 'results.json')
    bundle = read(H4 / 'bundles' / label / 'bundle.json')
    item = next(r for r in raw_cache[label]['results'] if r['id'] == row['catalogue_id'])
    baseline = raw_cache[label]['baselines'][item['baseline']]
    proof = baseline['proof']
    assert proof['profile']['name'] == 'gate' and proof['profile']['max_examples'] == 500
    changed_loaded = {}
    for name, origin in proof['module_origins'].items():
        rel = origin['path'].removeprefix('/work/')
        if rel in pins and origin['sha256'] != pins[rel]: changed_loaded[name] = {'path': rel, 'original_sha256': origin['sha256'], 'integrated_sha256': pins[rel]}
    row['integrated_loaded_changed_dependencies_not_branch_coverage'] = changed_loaded
    for target in row.get('targets', []):
        rel = target['path']
        original = bundle['source_files'].get(rel)
        target['integrated_file_sha256'] = pins.get(rel)
        target['transient_source_target_not_in_original_manifest'] = original is None
        target['integrated_whole_file_exact_to_original'] = original is not None and pins.get(rel) == original
        if original is None:
            target['required_transient_review'] = 'Retained mutation metadata introduces a scratch/source-text target outside original immutable manifest. Compare original seed/scanner contract; do not describe absence as unchanged producer bytes.'
        target['integrated_source_matches_r5_overlap_analysis'] = rel in r5['pins'] and pins[rel] == r5['pins'][rel]
    row['all_named_oracle_ASTs_exact_integrated'] = all(oracles[k]['integrated_named_oracle_AST_exact'] for k in row['oracle_records'])
    row['integrated_rebind_disposition'] = 'METADATA_BOUND_SEMANTIC_FIXTURE_REVIEW_REQUIRED'
    if all(t['integrated_whole_file_exact_to_original'] for t in row['targets']) and row['all_named_oracle_ASTs_exact_integrated'] and not changed_loaded:
        row['integrated_rebind_disposition'] = 'UNCHANGED_TARGET_ORACLE_AND_LOADED_MODULES_CANDIDATE_STATIC_SCANNER_INPUTS_STILL_CHECK'
    if any(t.get('scoped_producer_AST_exact') is False for t in row['targets']):
        for selector in row['primary_nodes']:
            # Parametrizations remain distinct in row provenance; function read can be shared.
            path, qualified = selector.split('::', 1)
            function = qualified.split('[', 1)[0]
            group_key = label + '|' + path + '::' + function
            entry = fixture_groups.setdefault(group_key, {'native_pack': label, 'original_source': bundle['source'],
                'path': path, 'function': function, 'original_selectors': [], 'affected_payload_ids': [],
                'required_review': 'Read original function and its actual fixture builder/strategy calls; bind noUSD/None conditions rather than infer from absence of literals or imported modules.'})
            if selector not in entry['original_selectors']: entry['original_selectors'].append(selector)
            if row['id'] not in entry['affected_payload_ids']: entry['affected_payload_ids'].append(row['id'])

summary = {
    'status': 'INTEGRATED_A70_METADATA_PINS_AND_ORACLE_AST_BINDING_COMPLETE_SEMANTIC_REBIND_OPEN',
    'source_head': manifest['head'], 'manifest_sha256': sha(ARCHIVE / 'manifest.json'),
    'zip_sha256': sha(ARCHIVE / 'source.zip'), 'source_files': 1278, 'all1278_source_pins_recomputed': True,
    'all13_final_KR12_pins_exact_r5': True,
    'first991_sha256': sha(H4 / 'acceptance/first991.json'), 'historical_payloads': len(rows),
    'native_pack_count': len(packs), 'historical_oracle_records': len(oracles),
    'named_oracle_AST_exact_records': sum(o['integrated_named_oracle_AST_exact'] for o in oracles.values()),
    'named_oracle_AST_unresolved_or_changed': [k for k, o in oracles.items() if not o['integrated_named_oracle_AST_exact']],
    'all_original_paths_retained_each_pack': all(not p['missing_original_paths'] for p in packs.values()),
    'target_whole_file_exact_count': sum(t['integrated_whole_file_exact_to_original'] for row in rows for t in row['targets']),
    'row_dispositions': dict(Counter(row['integrated_rebind_disposition'] for row in rows)),
    'bounded_changed_scope_fixture_function_groups': len(fixture_groups),
    'conditional_default_proof': {'path': str(HERE / 'default-path-and-constants-proof.json'), 'sha256': sha(HERE / 'default-path-and-constants-proof.json')},
    'rules': [
      'None/default serialization, old policyhash and dual-flow default source proofs are separate exact conditional AST reductions; existing old settlement/basis values must not be erased.',
      'Changed loaded modules are dependency overlap only. Unchanged target/oracle does not prove an unchanged caller branch; source scanner consumers may read files without importing them.',
      'Per-original fixture/strategy reasoning and actual historical call failure contracts determine reuse. No routine991 replay, no historical evidence rewrite, no donation of84 current functional passes as mutant cause.',
      'Separate KR12actual14 proof belongs to0691; source13 matches integratedA70 exactly, but integrated package/caller changes still need impact reasoning.',
    ],
    'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'tracked_source_or_old_receipt_writes': 0},
}
write(HERE / 'integrated-a70-rows.json', rows)
write(HERE / 'integrated-a70-oracles.json', oracles)
write(HERE / 'integrated-a70-pack-deltas.json', packs)
write(HERE / 'integrated-a70-changed-scope-fixture-groups.json', fixture_groups)
write(HERE / 'integrated-a70-inventory.json', summary)
print(json.dumps({'path': str(HERE / 'integrated-a70-inventory.json'), 'sha256': sha(HERE / 'integrated-a70-inventory.json'),
                  'oracles_exact': summary['named_oracle_AST_exact_records'], 'oracles_unresolved': len(summary['named_oracle_AST_unresolved_or_changed']),
                  'fixture_groups': len(fixture_groups), 'target_bytes_exact': summary['target_whole_file_exact_count']}))
