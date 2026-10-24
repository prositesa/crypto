"""Metadata-only independent consistency review; never executes project or mutant code."""
from pathlib import Path
from collections import Counter
import ast
import hashlib
import json

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE'
SOURCE = ARCHIVE / 'source'
manifest = json.loads((ARCHIVE / 'manifest.json').read_text(encoding='utf8'))
summary = json.loads((HERE / 'mapping-summary.json').read_text(encoding='utf8'))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert manifest['head'] == summary['source_head'] == '0431127aa1b6b7889d03898bb63f9b39ac77c50a'
assert len(manifest['files']) == 1257
assert summary['main_rows'] == 102 and summary['equivalent_report_rows'] == 8
rows = []
witnesses = []
files = []
for table in summary['tables']:
    path = Path(table['path'])
    assert sha(path) == table['sha256']
    data = json.loads(path.read_text(encoding='utf8'))
    assert data['schema'] == 'h4-pack-v1'
    assert data['source_head'] == manifest['head']
    assert data['source_manifest_sha256'] == sha(ARCHIVE / 'manifest.json')
    assert data['source_archive_sha256'] == manifest['archive_sha256']
    assert data['input_rows_preserved'] == table['rows'] == len(data['mutations'])
    assert data['previous_source_provenance']['head'] == 'b9096e80e6332ed7c37cd08ca5c6979001ea9a80'
    assert data['execution'].startswith('HOLD') or data['execution'].startswith('NEVER EXECUTE')
    (witnesses if table['task'] == 'MV14c-witnesses' else rows).extend(data['mutations'])
    files.append({'path': str(path), 'sha256': sha(path), 'rows': len(data['mutations'])})
assert len(rows) == len({row['id'] for row in rows}) == 102
assert Counter(row['status'] for row in rows) == {'READY': 98, 'BLOCKED': 4}
assert {row['origin']['id'] for row in rows if row['status'] == 'BLOCKED'} == {'CTX-1', 'CTX-2', 'CTX-3', 'CTX-4'}
assert len(witnesses) == 8 and all(row['status'] == 'EQUIVALENT' for row in witnesses)
by_id = {row['id']: row for row in rows}
for row in [*rows, *witnesses]:
    assert row['fresh_execution_credit'] == 0 and row['actual_execution'] is False
    assert row['static_anchor_matches'] == 1
    assert row['base_sha256'] == manifest['files'][row['path']] == sha(SOURCE / row['path'])
    assert row['tests'] == row['primary_nodes'] == row['namedprimary_nodes']
    assert row['tests'] and all('::' in node for node in row['tests'])
    assert row['expected_assertion'] == {'any_message_contains': []}
    assert row['static_syntax']['parsed'] is True and row['static_syntax']['execution'] is False
    for oracle in row['test_oracles']:
        path, name = oracle['selector'].split('::')
        assert oracle['test_path_sha256'] == manifest['files'][path] == sha(SOURCE / path)
        names = {node.name for node in ast.walk(ast.parse((SOURCE / path).read_text(encoding='utf8'))) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert name in names
        assert oracle['assertions'] or oracle['pytest_raises']
    original = row['original_row']
    assert row['application']['new'] == original['new']
    if row['origin']['id'] == 'K1-9':
        assert original['old'] == 'if name in self.functions and name not in stack:'
        assert row['application']['old'] == 'if name is not None and name in self.functions and name not in stack:'
    else:
        assert row['application']['old'] == original['old']
    if row['status'] == 'BLOCKED':
        assert row['historical_evidence']['causal_kind'] == 'decimal.Inexact'
        assert row['classifier_decision'] == 'BLOCKED_ONLY_PENDING_ROOT_NARROW_SEMANTIC_POLICY_REVIEW'
for row in witnesses:
    master = by_id[row['equivalent_to']]
    assert all(row[key] == master[key] for key in ['path', 'application', 'tests'])
for relative, digest in summary['source_referenced_pins'].items():
    assert digest == sha(SOURCE / relative)
assert summary['referenced_pins_identical_to_old_source']
review = {'status': 'STATIC_MAPPING_REVIEW_COMPLETE_EXECUTION_HOLD', 'mapping_complete': True,
          'execution_complete': False, 'phase_acceptance_claimed': False,
          'source_head': manifest['head'], 'source_files': 1257,
          'source_manifest_sha256': sha(ARCHIVE / 'manifest.json'), 'source_archive_sha256': manifest['archive_sha256'],
          'main_rows': 102, 'static_READY': 98, 'BLOCKED': 4, 'equivalent_report_rows': 8,
          'all_110_original_rows_preserved': True,
          'all_current_scoped_anchors_equal_one': True, 'all_named_primaries_resolve': True,
          'all_named_primaries_have_assertion_or_raises_oracles': True,
          'all_102_candidate_texts_AST_parse_only': True,
          'source_referenced_pins': len(summary['source_referenced_pins']),
          'referenced_source_and_test_bytes_unchanged_from_b909_to0431127': True,
          'K1_9_saved_adaptation': 'Only optional-name resolver guard in the same SET-1 helper branch; original tuple and adaptation SHA retained.',
          'unresolved_witnesses': summary['blocked'],
          'duplicate_accounting': {'MV14c': 'Eight exact old/new/path/tests report duplicates linked EQUIVALENT; no extra execution or credit.',
                                   'other_shared_payload_groups': summary['same_payload_groups'],
                                   'distinct_named_oracles_preserved': True},
          'obsolete_rows': summary['excluded_obsolete_plan_rows'],
          'execution': summary['execution'], 'catalogues': files,
          'mapping_summary_sha256': sha(HERE / 'mapping-summary.json'),
          'next': 'Root mapping review/release. CTX1..4 remain blocked until narrow semantic classifier decision; do not alter tests or rerun historical campaigns to satisfy tool wording.'}
(HERE / 'review.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf8')
print(json.dumps({'status': review['status'], 'main_rows': 102, 'READY': 98, 'BLOCKED': 4,
                  'equivalent': 8, 'review_sha256': sha(HERE / 'review.json')}))
