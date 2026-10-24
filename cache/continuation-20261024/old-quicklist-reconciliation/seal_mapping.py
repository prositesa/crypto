"""Map an obsolete quick list to retained terminal proof; no imports/tests/campaigns."""
import ast
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = ROOT / '.cache/continuation-20261024'
CURRENT = BASE / 'linux-archives/P4-CLOSE-97E/source'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def defs(path):
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    result = {}

    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                result[name] = node
                walk(node.body, name + '.')

    walk(tree.body)
    return result


def norm(node):
    return ast.dump(node, include_attributes=False)


first = read(BASE / 'h4-execution/acceptance/first1005.json')
binding = BASE / 'h4-execution/acceptance/source-bound-obligations-final-97e.json'
assert pin(binding)['sha256'].startswith('7a64518b')
assert read(binding)['distinct_payloads'] == 1005

r9_pack = BASE / 'h4-execution/packs/r9-041-boundary'
r9_run = BASE / 'h4-execution/runs/R9-041-BOUNDARY'
r9_peer = read(r9_pack / 'handoff-runtime-review.json')
assert r9_peer['status'] == 'CLOSED_INDEPENDENT_041_RUNTIME_REVIEW'
assert [(x['stage'], x['passed'], x['failed']) for x in r9_peer['trials']] == [
    ('baseline', 3, 0), ('mutant', 2, 1), ('restored', 3, 0)]
assert r9_peer['actual_failure']['nodeid'].endswith('[0]')
r9_rel = 'tests/unit/risk/test_engine_boundaries.py'
r9_then = BASE / 'linux-archives/P4-H4-041-BOUNDARY/source'
r9_now = CURRENT / r9_rel
assert (r9_then / r9_rel).read_bytes() == r9_now.read_bytes()
r9_catalogue = read(r9_pack / 'catalogue.json')
r9_mutant = next(r for r in r9_catalogue['mutations'] if r['id'] == 'H4-R9-R9-M02-041')
scope = r9_mutant['application'].get('scope')
producer = r9_mutant['path']
if scope:
    assert norm(defs(r9_then / producer)[scope]) == norm(defs(CURRENT / producer)[scope])

h3_run = BASE / 'linux-archives/P4-H3-RECOVERY/P4-H3-NATIVE177'
kr6_dir = BASE / 'linux-archives/KR6-FOUNDATION'


def native(path, expected):
    records = [json.loads(line.removeprefix('LINUX-GATE-RESULT '))
               for line in path.read_text(encoding='utf-8-sig').splitlines()
               if line.startswith('LINUX-GATE-RESULT ')]
    assert len(records) == 1
    steps = [s for k, s in records[0]['steps'].items() if k.startswith('pytest')]
    assert len(steps) == 1 and steps[0]['report']['outcomes'] == {'passed': expected}
    assert steps[0]['report']['failures'] == [] and steps[0]['report']['skips'] == {}
    return {'log': pin(path), 'passed': expected, 'report': steps[0]['report']}


h3 = native(h3_run / 'run.log', 177)
kr6 = native(kr6_dir / 'run.log', 117)
h3_rel = 'tests/unit/risk/test_hardening_gates.py'
assert (BASE / 'linux-archives/P4-H3-RECOVERY/source' / h3_rel).read_bytes() == (CURRENT / h3_rel).read_bytes()
r14_result = BASE / 'linux-archives/R14-PROPERTY-DOMAINS/thorough3-result.json'
r14 = read(r14_result)
assert r14['counts_proven_10000_each'] and r14['source_unchanged']
assert len(r14['statistics']) == 3
assert all(row['counts'] == [[10000, 0, 0]] and row['max_examples_stop'] for row in r14['statistics'].values())
r14_qualification = BASE / 'thorough-A70-diagnosis/diagnosis.json'
assert pin(r14_qualification)['sha256'].startswith('f4d1a0d9')
residual = BASE / 'gate-closure-180/native-independent-review.json'
residual_review = read(residual)
assert residual_review['native']['report']['outcomes'] == {'passed': 234}
assert sum(row['old_failed_unique_nodes'] for row in residual_review['four_causes'].values()) == 126

r9_case = 'tests/unit/risk/test_engine_boundaries.py::test_economic_depth_age_includes_equality_when_the_gate_also_allows_it'
rows = [
    {'old_item': 'H4 remainder/MV01 controls/47 original obligations afterfirst956',
     'current_status': 'CLOSED_SOURCE_BOUND_OBLIGATIONS_NOT_FULL_H4_GATE',
     'what_is_proved': 'All1031 original rows dispositioned:1015 causal+14 documented equivalents+2 approved supersessions;1005 distinct accepted full payloads. The old47 rows are13 MV0/MV1+20KR0+14KR12, now covered/dispositioned. first956→972(+16 MV01 payloads)→990(+18KR0)→991(+1literalINDEP02)→1005(+14KR12). Extra M0-8 spellings/aliases are not extra original obligations or own20 credit.',
     'evidence': [pin(binding), pin(BASE / 'h4-execution/acceptance/first1005.json'),
                  pin(BASE / 'final-integrated-batch-review/dddaf3b505/original1031-disposition-review.json')],
     'do_not_repeat': 'No replay of old956, actual complete controls or1005 mutation campaigns. Existing raw INFRA/UNRELATED and bounded qualifications stay unchanged.'},
    {'old_item': 'R9 economic-depth equality3 tests',
     'current_status': 'ALREADY_IMPLEMENTED_NATIVE_VERIFIED_AND_ACCEPTED_ONCE',
     'nodeids': [r9_case + f'[{offset}]' for offset in (-1, 0, 1)],
     'what_is_proved': 'At max age−1ns and equality, actual evaluate approves literal quantity.750; at max age+1ns it refuses exactly LIQUIDITY_UNKNOWN/noapproval. The fixture tightens economic age to meet the unchanged external gate, so that gate cannot mask the economic equality.',
     'causal_trace': 'Pristine3PASS; same original041 strict< mutant2PASS/1actual call AssertionError at offset0; restored3PASS. Three distinct cases/nine executions/one accepted fault, not nine new tests or faults. Original04315PASS survivor remains0credit.',
     'source_binding': {'native_head': r9_peer['source_head'], 'current97e_test_whole_bytes_exact': True,
                        'test': pin(r9_now), 'accepted_mutant_scope': scope,
                        'current97e_accepted_producer_scope_AST_exact': bool(scope),
                        'producer': producer, 'qualification': pin(binding)},
     'evidence': [pin(r9_pack / 'handoff-runtime-review.json'), pin(r9_run / 'results.json'),
                  pin(r9_run / 'baseline-213f67d9b80e94a7526177d7.log'),
                  pin(r9_run / 'row-H4-R9-R9-M02-041-52e0e1f6dfd7.log'),
                  pin(r9_run / 'row-H4-R9-R9-M02-041-52e0e1f6dfd7-restored.log')],
     'do_not_repeat': 'Do not add or rerun these3. Already accepted as H4-R9-R9-M02-041 in first1005.'},
    {'old_item': 'Residual180 /126 original new failures after234',
     'current_status': 'FOCUSED_CAUSAL_CLOSURE_COMPLETE',
     'what_is_proved': 'Actual234 nativePASS/0fail/skip on0431127 source1257, covering all126 old unique failures:122glossary+2OKXhost+1golden+1venue registry. Exact146 unique selector targets,234 cases; not estimated147. Original180 fullRED remains preserved.',
     'evidence': [pin(residual), pin(BASE / 'linux-archives/P4-RESIDUAL-CLOSURE/P4-RESIDUAL-CLOSURE-FOCUSED/result.json')],
     'do_not_repeat': 'No replay of234 or oldobsolete wholegate. Final current-source gate requirement is separate and not satisfied by this focus.'},
    {'old_item': 'R14 three formerly finite properties',
     'current_status': 'ACTUAL_THREE_TIMES10000_COMPLETE_QUALIFIED_AND_EXCLUDED_FROM_CURRENT37',
     'what_is_proved': 'Native3PASS on ceee55; each property actually generated10000passing/0failing/0invalid and stopped at max_examples. Raw log SHAedd504ab. Exact original function/local helper ASTs and non-Kraken USD-M/USDT domain requalified to current97e; these3 are excluded from the continuing37.',
     'nodes': r14['nodes'], 'evidence': [pin(r14_result), pin(r14_qualification),
                  pin(BASE / 'linux-archives/P4-CLOSE-97E/P4-THOROUGH37/launch-spec.json')],
     'do_not_repeat': 'No rerun of these3 or original33 campaigns. Pending remaining37 actual statistics are separate; old wall-timeout dots earn0numeric credit.'},
    {'old_item': 'H3 recovery/hardening177',
     'current_status': 'NATIVE_FOCUSED177_AND_CAUSAL_CONTROLS_COMPLETE',
     'what_is_proved': 'Actual177 nativePASS/0fail/skip on eddc7c586/1256pins unchanged. Seven scoped reverse controls and independent reviews retained, including original survivor history. Current97e H3 test file bytes are exact; later producer changes are covered only by existing source-bound impact qualifications and required final gate, not relabeled as a fresh177 execution.',
     'evidence': [pin(h3_run / 'result.json'), h3['log'],
                  pin(BASE / 'h3-recovery/final-verification.json'), pin(BASE / 'h3-recovery/kr4-independent-review.json')],
     'do_not_repeat': 'No repeat177 or seven existing control campaigns.'},
    {'old_item': 'KR6 foundation117 GREEN partial',
     'current_status': 'OFFLINE_FOUNDATION_FOCUS_COMPLETE_FULL_KR6_AND_PR10_FINAL_GATE_OPEN',
     'what_is_proved': 'Actual117 nativePASS/0fail/skip on5ad6572/1267pins unchanged, two offline classifier/governor modules, retained fixtures, K6-5 actual kill/restored and independent semantic/byte reviews. Twelve foundation paths remain on PR10; this is not full KR6 public-client/runtime/config/parser/ARM delivery or a final authoritative merge-source gate.',
     'evidence': [pin(kr6_dir / 'result.json'), kr6['log'],
                  pin(BASE / 'pr10-foundation-audit/conclusion.json'), pin(BASE / 'kr6-foundation/independent-review.json')],
     'do_not_repeat': 'Retain117 focused proof. Follow existing PR10-after-PR9 integration/gate plan; no foundation rewrite or full-KR6 scope creep.'},
]

result = {
    'status': 'OLD_QUICKLIST_RECONCILED_TO_CURRENT_EVIDENCE_NO_NEW_WORK_OR_CREDIT',
    'current_phase4_source_binding': pin(binding),
    'rows': rows,
    'R9_specific_missing_work': 0,
    'current_open_not_reopened_old_items': [
        'Actual final same-coherent-source authoritative pair and remaining required property statistics.',
        'Final integrated batch/report/formal exit/verified publication, plus the separately planned PR10 integration.',
        'Full KR6 broader implementation remains separate; focused foundation completion is not a full KR6 acceptance claim.'
    ],
    'no_extra_gate_requirement_invented': True,
    'no_old_full_gate_REDs_relabeled': True,
    'frozen_Grok_parser3_untouched': True,
    'actions': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'Docker_or_Git': 0,
                'source_edits': 0, 'provider_calls': 0, 'new_campaign': 0},
    'phase4_acceptance': False,
}
path = OUT / 'mapping.json'
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': pin(path), 'mapped_old_items': len(rows), 'R9_nodes': rows[1]['nodeids'],
                  'R9_scope': scope, 'R9_missing_work': 0}, indent=2))
