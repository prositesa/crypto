"""Bounded saved-proof check for two declaration rows; not the independent 12-row audit."""
import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parent
EXECUTION = OUT.parents[2]
RUN = EXECUTION / 'runs/MV01-12-CEF'
ROOT = EXECUTION.parents[2]
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


result_path = RUN/'results.json'
result_pin = pin(result_path)
results = load(result_path)
assert results['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
module = 'tests.architecture.rules.scope'
target_path = 'tests/architecture/rules/scope.py'
expected_module_path = '/work/' + target_path
test_path = 'tests/unit/boundary/test_scope_mv_rule.py'
test_source = (SOURCE/test_path).read_text(encoding='utf-8')
import_node, = [node for node in ast.parse(test_source).body if isinstance(node, ast.ImportFrom) and node.module == module]
assert {'scan_scope_law', 'VENUE_READS'} <= {alias.name for alias in import_node.names}
records = []
for row in results['results']:
    if row['id'] not in {'H4-MV0-M0-5','H4-MV0-M0-6'}:
        continue
    stages = []
    baseline = results['baselines'][row['baseline']]
    restored = row['restored_recheck']
    for label, trial, expected in [('baseline',baseline,row['base_sha256']),('mutant',row,row['mutant_sha256']),('restored',restored,row['base_sha256'])]:
        proof_path = RUN/trial['import_proof']
        proof = load(proof_path)
        assert proof == trial['proof']
        assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
        assert not proof['bytecode_before_imports'] and not proof['bytecode_after_tests']
        assert proof['source_target'] == {'kind':'source_text','path':target_path,'sha256':expected}
        for field in ('target_before','target_after'):
            assert proof[field] == {'kind':'source_text','path':expected_module_path,'sha256':expected}
        actual = proof['module_origins'][module]
        assert actual == {'path':expected_module_path,'sha256':expected}
        assert proof['module_origins']['tests.unit.boundary.test_scope_mv_rule'] == {'path':'/work/'+test_path,'sha256':sha((SOURCE/test_path).read_bytes())}
        assert proof['module_origins_before'].get(module) is None
        assert not trial['junit']['errors'] and not trial['junit']['skipped']
        if label != 'mutant':
            assert trial['status'] == 'BASELINE_PASS' and trial['exit'] == 0 and not proof['failures']
        else:
            assert trial['status'] == 'KILLED_CANDIDATE' and trial['exit'] == 1
            assert all(item['when'] == 'call' and item['actual_assertion'] and item['exception_type'] == 'AssertionError' for item in proof['failures'])
        xml_path = RUN/trial['junit_file']
        cases = list(ET.parse(xml_path).getroot().iter('testcase'))
        assert len(cases) == trial['junit']['cases']
        stages.append({'stage':label,'proof':pin(proof_path),'xml':pin(xml_path),'pid':proof['pid'],
            'target_file_before_hash':proof['target_before']['sha256'],'target_file_after_hash':proof['target_after']['sha256'],
            'module_at_configure':None,'module_at_session_finish':actual,
            'module_at_configure_note':'Source-text target imports at test collection after pytest_configure; before module-origin evidence is genuinely absent, not fabricated.',
            'actual_native_test_module':proof['module_origins']['tests.unit.boundary.test_scope_mv_rule'],
            'call_assertion_failures':[{'nodeid':item['nodeid'],'exception_type':item['exception_type'],'when':item['when'],'message':item['message']} for item in proof['failures']]})
    assert len({stage['pid'] for stage in stages}) == 3
    assert row['byte_exact_restored'] and row['whole_private_inventory_restored']
    records.append({'id':row['id'],'target_path':target_path,'stages':stages,
        'cause':'The exact frozen native test imports scan_scope_law/VENUE_READS from this module, then actual call-phase assertions fail for missing Bybit hosts or admitted trade/order. Target byte hash is exact both before/after child, and loaded module.__file__/hash match sealed candidate in final real sys.modules proof.',
        'recommendation':'Root may explicitly qualify actual import/file proof from saved native evidence without replay. This is not a claimed configure-time module import or automatic new credit.'})
assert len(records) == 2 and pin(result_path) == result_pin
receipt = {'status':'BOUNDED_ACTUAL_SCOPE_IMPORT_HASH_PROOF_PRESENT_NO_REPLAY_PROPOSED',
    'run':'MV01-12-CEF','results':result_pin,'rows':records,
    'scope':'Only two helper-module declarations; full independent twelve-row primary audit belongs to handoff_audit.',
    'native_configure_before_module_proof':False,'native_final_loaded_module_and_before_after_file_hashes':True,
    'frozen_test_direct_import':{'path':test_path,'sha256':sha((SOURCE/test_path).read_bytes()),'line':import_node.lineno,'source':ast.get_source_segment(test_source,import_node)},
    'raw_results_or_catalogue_changed':False,'native_runs':0,'reruns_proposed':0,'H4_credit':0,
    'original_kind_history_retained':'source_text, unchanged; stronger python_module designation remains proposal-only metadata overlay.',
    'next':'Root per-row exact proof qualification if sufficient; do not repeat baseline/trials already proving this actual module behavior.'}
target = OUT/'actual-scope-import-proof.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':receipt['status'],'sha256':sha(target.read_bytes())}))
