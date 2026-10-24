"""Audit saved native create-spelling artifacts only, without importing project/driver code."""
from pathlib import Path
import ast
import hashlib
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
RUN = H4 / 'runs/MV0-M08-FOUR-SPELLINGS-CEF'
ARCHIVE = H4.parent / 'linux-archives/P4-H4-041-BOUNDARY'

def sha(data): return hashlib.sha256(data).hexdigest()
def read(path): return json.loads(path.read_bytes())
def encoded(value): return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')

manifest = read(ARCHIVE / 'manifest.json')
files = manifest['files']
assert len(files) == 1257
assert {name: sha((ARCHIVE / 'source' / name).read_bytes()) for name in files} == files
report = read(RUN / 'results.json')
host = read(RUN / 'host-result.json')
request = read(RUN / 'host-request.json')
launcher = read(H4 / 'launchers/MV0-M08-FOUR-SPELLINGS-CEF-result.json')
catalogue_path = Path(__file__).with_name('catalogue.json')
catalogue = read(catalogue_path)
rows = {row['id']: row for row in catalogue['mutations']}
assert sha(catalogue_path.read_bytes()) == report['catalogue_sha256']
assert len(rows) == 4 and report['summary'] == {'KILLED_CANDIDATE': 4}
assert host['inner'] == report and len(report['baselines']) == 1
assert host['exit'] == launcher['exit'] == 0 and host['error'] is None and not host['timed_out']
assert report['completed_selected_rows'] and report['source_unchanged'] and report['private_fully_restored']
assert files == report['private_postinstall_inventory'] == request['source_files_before'] == host['source_files_after']
assert set(rows) == set(report['selected_ids']) == {row['id'] for row in report['results']}
target_path = 'src/trader_domain/scratch_mv0.py'
primary = ['tests/architecture/test_venue_static.py::test_every_binary_branch_over_the_segments_is_listed_and_guarded']
assert target_path not in files and not (ARCHIVE / 'source' / target_path).exists()
assert not (RUN / 'active-mutation.json').exists()
pins = {}
phases = []
profile = {'database_is_none': True, 'deadline_is_none': True, 'derandomize': True, 'max_examples': 500, 'name': 'gate'}

def phase_check(label, phase, candidate=None):
    proof_path = RUN / phase['import_proof']
    proof = read(proof_path)
    assert proof == phase['proof']
    assert proof['finished'] and proof['configured'] and not proof['integrity_errors']
    assert proof['pytest_exit'] == phase['exit']
    assert proof['collected_nodeids'] == primary and proof['profile'] == profile
    assert proof['version'] == '3.14.8' and proof['platform'] == 'linux' and proof['machine'] == 'x86_64'
    assert proof['executable'] == '/opt/venv/bin/python' and proof['cwd'] == '/work'
    assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1
    assert not proof['bytecode_before_imports'] and not proof['bytecode_after_tests'] and not phase['unexpected_live_processes']
    expected = dict(files)
    target_sha = None if candidate is None else sha(candidate)
    if candidate is not None: expected[target_path] = target_sha
    child_path = RUN / (phase['import_proof'].removesuffix('.imports.json') + '.request.json')
    child = read(child_path)
    assert child['expected_private_inventory'] == expected and not child['removed_private_bytecode']
    assert child['targets'] == primary
    assert child['target']['sha256'] == target_sha and child['target']['path'] == target_path
    src = sorted(name for name in expected if name.startswith('src/') and name.endswith('.py'))
    assert len(src) == (304 if candidate is None else 305)
    for key in ['source_scan_collection', 'source_scan_after']:
        scan = proof[key]
        assert scan['native_SRC_CODE_count'] == len(src)
        assert scan['native_SRC_CODE_sha256'] == sha(encoded(src))
        assert scan['created_path_in_native_SRC_CODE'] is (candidate is not None)
        assert scan['native_scanner_primary'] == primary[0] and scan['no_scratch_module_import_claim']
        assert scan['sha256'] == files['tests/architecture/test_venue_static.py']
    assert proof['target_before'] == proof['target_after']
    assert proof['target_before']['sha256'] == target_sha and proof['target_before']['import_claim'] is False
    if candidate is None:
        assert proof['target_before']['base_absent']
    else:
        assert proof['target_before']['ast_sha256'] == sha(ast.dump(ast.parse(candidate), include_attributes=False).encode('utf-8'))
    for name, origin in proof['module_origins'].items():
        assert origin['path'].startswith('/work/') and name != 'trader_domain.scratch_mv0'
        assert files[origin['path'].removeprefix('/work/')] == origin['sha256']
    xml = ET.parse(RUN / phase['junit_file'])
    assert len(xml.findall('.//testcase')) == 1 and not xml.findall('.//error') and not xml.findall('.//skipped')
    gate = read(RUN / phase['gate_report'])
    assert gate == phase['gate'] and not gate['skips']
    if candidate is None:
        assert phase['status'] == 'BASELINE_PASS' and phase['exit'] == 0
        assert not xml.findall('.//failure') and not proof['failures'] and gate['outcomes'] == {'passed':1}
    else:
        assert phase['status'] == 'KILLED_CANDIDATE' and phase['exit'] == 1
        assert len(xml.findall('.//failure')) == len(proof['failures']) == 1 and gate['outcomes'] == {'failed':1}
        failure = proof['failures'][0]
        assert failure['nodeid'] == primary[0] and failure['when'] == 'call'
        assert failure['actual_assertion'] and failure['exception_type'] == 'AssertionError'
        assert target_path in failure['message'] and '[VEN-1] unlisted branch in host' in failure['message']
    for path in [proof_path, child_path, RUN / phase['gate_report'], RUN / phase['junit_file'], RUN / phase['log']]:
        pins[str(path.relative_to(ROOT)).replace('\\','/')] = sha(path.read_bytes())
    phases.append({'phase':label, 'pid':phase['pid'], 'cases':1, 'failures':int(candidate is not None), 'native_SRC_CODE_count':len(src), 'native_SRC_CODE_sha256':sha(encoded(src))})

baseline = next(iter(report['baselines'].values()))
phase_check('baseline', baseline)
payloads=[]
for trial in report['results']:
    row=rows[trial['id']]
    assert row['primary_nodes'] == row['tests'] == primary
    assert row['path'] == target_path and row['base_absent'] and row['base_sha256'] is None
    assert row['application']['kind'] == 'create_sealed_source' and row['application']['expected_absent']
    candidate=row['application']['new'].encode('utf-8')
    assert sha(candidate)==trial['mutant_sha256']==row['candidate_mutant_sha256']
    assert row['origin']['id']=='M0-8' and row['origin']['row_index']==7
    origin_path=Path(row['origin']['catalogue'])
    assert sha(origin_path.read_bytes())==row['origin']['sha256']
    phase_check(row['id'],trial,candidate)
    assert trial['base_absent'] and trial['base_absence_restored'] and trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
    restored=trial['restored_recheck']
    phase_check(row['id']+'-restored',restored)
    assert restored['proof']['collected_nodeids']==baseline['proof']['collected_nodeids']
    assert restored['proof']['effective_test_settings']==baseline['proof']['effective_test_settings']
    recovery_path=RUN/(trial['import_proof'].removesuffix('.imports.json')+'.recovery.json')
    recovery=read(recovery_path)
    assert recovery['bundle_sha256']==report['bundle_sha256'] and recovery['mutant_sha256']==sha(candidate)
    assert recovery['base_absent'] and recovery['original_sha256'] is None and recovery['restored'] and recovery['whole_inventory_restored']
    backup=RUN/recovery['backup']
    assert read(backup)=={'path':target_path,'base_absent':True,'source_head':manifest['head']}
    for path in [origin_path,recovery_path,backup]:pins[str(path.relative_to(ROOT)).replace('\\','/')]=sha(path.read_bytes())
    payloads.append({'id':row['id'],'candidate_sha256':sha(candidate),'candidate_AST_sha256':sha(ast.dump(ast.parse(candidate),include_attributes=False).encode('utf-8')),
                     'actual_primary_failure':trial['proof']['failures'][0],'original':row['origin']})
assert len({p['pid'] for p in phases})==len(phases)==9
assert len({p['candidate_sha256'] for p in payloads})==4
assert {row['id'].removeprefix('H4-MV0-M0-8-') for row in rows.values()}=={'enum-member','value-string','enum-alias','match-value'}
for path in [ARCHIVE/'manifest.json',catalogue_path,RUN/'results.json',RUN/'host-result.json',RUN/'host-request.json',H4/'launchers/MV0-M08-FOUR-SPELLINGS-CEF-result.json']:
    pins[str(path.relative_to(ROOT)).replace('\\','/')]=sha(path.read_bytes())
out={'status':'CLOSED_INDEPENDENT_MV0_M08_FOUR_SPELLINGS_NATIVE_REVIEW','issues':[],
     'source_head':manifest['head'],'source_files':1257,'bundle_sha256':report['bundle_sha256'],'catalogue_sha256':report['catalogue_sha256'],
     'raw_summary':report['summary'],'phases':phases,'native_test_executions':9,'distinct_test_nodes':1,'original_obligations':1,'amended_fault_spellings':4,
     'payloads':payloads,'all_source_private_full_inventory_and_absence_restored':True,'active_journal_absent':True,
     'source_scope':'Native SRC_CODE complete304 before,305 with exactly the current candidate scratch file, identical304 after each removal. Each full membership hash recomputed independently against request/manifest; scanner/module/helper origins pinned to /work frozen files. Created file is parsed/scanned as source, never imported.',
     'limits':['Four fresh actual call AssertionErrors from the original named scanner oracle; not compile/import/construction errors.', 'One original M0-8 obligation with four amendment-required spellings, not four independent original plan obligations.', 'No status rewriting, runtime rerun, tests, Docker, source edits or project imports by reviewer.'],
     'raw_sha256':pins}
path=Path(__file__).with_name('handoff-runtime-review.json')
path.write_bytes(encoded(out))
print(json.dumps({'status':out['status'],'sha256':sha(path.read_bytes()),'path':str(path)}))
