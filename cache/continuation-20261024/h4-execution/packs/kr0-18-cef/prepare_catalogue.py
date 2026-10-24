"""Bind reviewed KR0 rows and deduplicate saved complete proofs; no test execution."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path('C:/Users/NSDAA/CRYPTO')
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
OUT = Path(__file__).resolve().parent
OLD = H4 / 'packs/kr0-proposal'
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
SOURCE = ARCHIVE / 'source'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def read(path):
    return json.loads(path.read_bytes())


def save(name, value):
    path = OUT / name
    with path.open('xb') as stream:
        stream.write((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
    return pin(path)


inputs = [(OLD / 'catalogue.json', '487226c3ddd0504cd2ec8328d59582d7c2f19b1b023dd974c40bcc74011a841f'),
          (OLD / 'kr4-source-review.json', '5d82ff3f84ed77e07af1f303c1136d5107521b9b5c91deca6a7cffd9d7908e73'),
          (OLD / 'kr4-supersession-metadata-overlay.json', '0b7bf29e435edf99a346eeb78ed2a97dca596b4c5ff56e6a5e711b240ae095b1'),
          (H4 / 'acceptance/first956.json', '6f3e01e221de5a999e1d969dc871c5ca76bd5a682a2272fab6f3d2e1c43094a1'),
          (ARCHIVE / 'manifest.json', '8cc3d6622de74f2f314e355c9d47d2d8469efe789af1559cd87ef03ee6c72630')]
for path, expected in inputs:
    assert pin(path)['sha256'] == expected
original, independent, accepted, manifest = read(inputs[0][0]), read(inputs[1][0]), read(inputs[3][0]), read(inputs[4][0])
assert accepted['total_accepted'] == accepted['unique_complete_target_edits'] == len(accepted['kill_table']) == 956
assert len(original['mutations']) == 20 and manifest['head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert len(manifest['files']) == 1257
rows = [copy.deepcopy(row) for row in original['mutations'] if row['status'] == 'READY']
held = [copy.deepcopy(row) for row in original['mutations'] if row['status'] != 'READY']
assert len(rows) == 18 and len(held) == 2
assert {row['id'] for row in held} == {'H4-KR0-K0-10', 'H4-KR0-KR0R-9'}


def descriptor(row):
    targets = row.get('targets')
    if targets is None:
        return ((row['path'], row['base_sha256'], row.get('mutant_sha256', row.get('candidate_mutant_sha256'))),)
    return tuple(sorted((target['path'], target['base_sha256'], target['mutant_sha256']) for target in targets))


def named(node):
    return node.split('[', 1)[0]


def scope_nodes(node, prefix=''):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            yield name, child
            yield from scope_nodes(child, name + '.')
        else:
            yield from scope_nodes(child, prefix)


dedup, bodies, diff = [], [], ''
for row in rows:
    raw = (SOURCE / row['path']).read_bytes()
    assert sha(raw) == row['base_sha256'] == manifest['files'][row['path']]
    text = raw.decode()
    application = row['application']
    start, end = 0, len(text)
    scope = application['scope']
    if scope is not None:
        found = [node for name, node in scope_nodes(ast.parse(text)) if name == scope]
        assert len(found) == 1
        node = found[0]
        lines = text.splitlines(keepends=True)
        first = min([node.lineno, *[d.lineno for d in getattr(node, 'decorator_list', ())]])
        start, end = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
    piece = text[start:end]
    assert piece.count(application['old']) == application['expected_matches'] == 1
    changed = (text[:start] + piece.replace(application['old'], application['new'], 1) + text[end:]).encode()
    assert sha(changed) == row['candidate_mutant_sha256'] and changed != raw
    if row['path'].endswith('.py'):
        compile(changed, row['path'], 'exec', dont_inherit=True)
    elif row['path'] == 'pyproject.toml':
        tomllib.loads(changed.decode())
    matches = [item for item in accepted['kill_table'] if descriptor(item) == descriptor(row)]
    shared = [{'accepted_id': item['id'], 'selectors': sorted({named(n) for n in item['primary_nodes']} & {named(n) for n in row['primary_nodes']})}
              for item in accepted['kill_table'] if {named(n) for n in item['primary_nodes']} & {named(n) for n in row['primary_nodes']}]
    dedup.append({'id': row['id'], 'complete_target_descriptor': descriptor(row), 'accepted_complete_matches': [item['id'] for item in matches],
                  'same_original_named_primary_selectors_other_payloads': shared, 'prior_kill_reused': False})
    assert not matches, 'Already accepted identical complete payload; do not prepare a replay'
    bodies.append({key: row[key] for key in ('id', 'origin', 'description', 'requirement', 'path', 'base_sha256', 'candidate_mutant_sha256', 'target_kind', 'application', 'tests', 'primary_nodes')})
    diff += '# ' + row['id'] + '\n' + ''.join(difflib.unified_diff(text.splitlines(True), changed.decode().splitlines(True), fromfile='original/' + row['path'], tofile=row['id'] + '/' + row['path']))
assert len({descriptor(row) for row in rows}) == 18
catalogue = {key: original[key] for key in ('schema', 'source_head', 'source_manifest_sha256', 'source_archive_sha256')}
catalogue.update(pack_id='KR0-18-CEF', mutations=rows, status='PREPARED_ELIGIBILITY_ONLY_ROOT_NATIVE_RELEASE_PENDING', acceptance_credit=0,
                 original20_preserved_in=str(OLD / 'catalogue.json'), held2_dispositions_not_applied=True)
cat_pin = save('catalogue.json', catalogue)
dedup_pin = save('dedup-first956.json', {'status': '18_COMPLETE_PAYLOADS_DISTINCT_FROM_ALL956_AND_EACH_OTHER', 'accepted_input': pin(inputs[3][0]),
    'identity_policy': 'Complete sorted(path,base,whole-mutant) target set; an individual composite half is not an accepted complete identity. Named selectors normalized only by parameter suffix; shared selectors are not a duplicate payload.',
    'rows': dedup, 'prior_exact_mutant_proof_replayed': 0, 'native_executions': 0})
with (OUT / '18-bodies.patch').open('xb') as stream:
    stream.write(diff.encode())
summary_pin = save('18-body-node-summary.json', {'rows': bodies, 'ready_original_ids': [row['origin']['id'] for row in rows], 'mutations': 18,
    'target_paths': sorted({row['path'] for row in rows}), 'unique_test_selectors': sorted({n for row in rows for n in row['tests']}),
    'unique_primary_selectors': sorted({n for row in rows for n in row['primary_nodes']}), 'payload_selector_kind_rows_exact_original': True,
    'whole_changed_file_static_compile_or_TOML_parse_only': 18, 'native_collection_or_green_baseline_not_claimed': True})
sup_pin = save('two-supersessions-proposed.json', {'status': 'ROOT_EXPLICIT_SUPERSEDED_DISPOSITION_PENDING_ZERO_CREDIT', 'overlay': pin(inputs[2][0]),
    'original20': pin(inputs[0][0]), 'independent_review': pin(inputs[1][0]), 'authority': independent['stage_supersession_authority'],
    'supersessions': independent['supersessions'], 'original_held_rows': held, 'H4_credit': 0,
    'note': 'Native pack contains only original18 READY rows. The two frozen original rows remain BLOCKED until root explicitly adopts the proposed SUPERSEDED overlay. No old UNKNOWN kernel or stale allowlist is transplanted.'})
assert read(OUT / 'catalogue.json')['mutations'] == [row for row in original['mutations'] if row['status'] == 'READY']
for path, expected in inputs:
    assert pin(path)['sha256'] == expected
receipt_pin = save('preparation-review.json', {'status': 'SOURCE_DEDUP_CATALOGUE_READY18_BUNDLE_PREPARE_PENDING_NO_EXECUTION', 'inputs': [pin(path) for path, _ in inputs],
    'catalogue': cat_pin, 'dedup': dedup_pin, 'body_node_summary': summary_pin, 'body_diffs': pin(OUT / '18-bodies.patch'), 'two_supersessions': sup_pin,
    'generator': pin(Path(__file__)), 'native_executions': 0, 'producer_or_test_changes': 0, 'credit': 0,
    'counts': {'original': 20, 'ready_exact': 18, 'held_supersession_proposals': 2, 'within18_complete_duplicates': 0, 'accepted956_complete_duplicates': 0,
               'source_paths': len({row['path'] for row in rows}), 'unique_test_selectors': len({n for row in rows for n in row['tests']})},
    'root_next': 'Review new catalogue and bundle, approve two supersession dispositions explicitly, and release native18 only. No run is authorized by preparation.'})
print(json.dumps({'status': 'CATALOGUE18_READY_NOT_EXECUTED', 'catalogue': cat_pin, 'review': receipt_pin}))
