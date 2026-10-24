"""Independent artifact-only KR0 audit; never imports or executes project code."""
from pathlib import Path
import ast
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
H4 = HERE.parents[1]
RUN = H4 / 'runs/KR0-18-CEF'
BUNDLE = H4 / 'bundles/KR0-18-CEF'
BASE = H4.parent / 'linux-archives/P4-H4-041-BOUNDARY/source'
pins = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    pins[str(path.relative_to(H4.parent.parent.parent)).replace('\\', '/')] = sha(path)
    return json.loads(path.read_bytes())


def key(row):
    targets = row.get('targets') or [{'path': row['path'], 'mutant_sha256': row['mutant_sha256']}]
    return tuple(sorted((t['path'].replace('\\', '/'), t['mutant_sha256']) for t in targets))


result = read(RUN/'results.json')
host = read(RUN/'host-result.json')
bundle = read(BUNDLE/'bundle.json')
catalogue = read(HERE/'catalogue.json')
assert catalogue == read(BUNDLE/'catalogue.json')
manifest = read(BUNDLE/'source-manifest.json')
wrapper = read(H4/'launchers/KR0-18-CEF-result.json')
parent = read(H4/'acceptance/first972.json')
superseded = read(HERE/'root-two-supersessions.json')
assert sha(H4/'acceptance/first972.json') == '368bf296b76acc35cee4742a90d68f31b9fd1ec4e795e2251a29d1a8c0f3c196'
assert result['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
assert result['source_unchanged'] and result['private_fully_restored'] and result['completed_selected_rows']
assert wrapper['exit'] == host['exit'] == 0 and host['error'] is None and not host['timed_out']
assert host['inner'] == result
assert result['snapshot']['files'] == len(manifest['files']) == len(bundle['source_files']) == 1257
assert manifest['files'] == bundle['source_files'] == host['source_files_after'] == result['private_postinstall_inventory']
assert all(sha(BASE/path) == digest for path,digest in manifest['files'].items())
assert result['source_head'] == manifest['head'] == bundle['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert sha(BUNDLE/'bundle.json') == result['bundle_sha256']
assert sha(H4/'launchers/KR0-18-CEF.log') == wrapper['log_sha256']
assert result['native_runtime']['platform'] == 'linux' and result['native_runtime']['machine'] == 'x86_64'
assert result['native_runtime']['python'].startswith('3.14.8 ')
for path,digest in bundle['harness_sha256'].items():
    assert sha(BUNDLE/path) == digest
for name,digest in result['locks'].items():
    assert digest == manifest['files'][name]
assert result['environment']['HYPOTHESIS_PROFILE'] == 'gate'
assert all(step['exit'] == 0 and not step['unexpected_live_processes'] for step in result['preparation'])

all_pids = set()
case_sets = {}
total_cases = 0
failure_count = 0
origins = {}


def audit_process(item, baseline=False):
    global total_cases, failure_count
    proof = read(RUN/item['import_proof'])
    gate = read(RUN/item['gate_report'])
    request = read(RUN/(item['import_proof'].replace('.imports.json','.request.json')))
    assert proof == item['proof'] and gate == item['gate']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
    assert proof['platform'] == 'linux' and proof['machine'] == 'x86_64'
    assert proof['cwd'] == '/work' and proof['executable'] == '/opt/venv/bin/python'
    assert proof['profile'] == {'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}
    assert proof['pid'] == item['pid'] and proof['pid'] not in all_pids
    all_pids.add(proof['pid'])
    assert not item['unexpected_live_processes'] and not proof['bytecode_after_tests'] and not proof['bytecode_before_imports']
    assert item['junit']['errors'] == item['junit']['skipped'] == 0 and not item['junit']['missing']
    xml_path = RUN/item['junit_file']
    pins[str(xml_path.relative_to(H4.parent.parent.parent)).replace('\\','/')] = sha(xml_path)
    xml = ET.fromstring(xml_path.read_bytes())
    cases = list(xml.iter('testcase'))
    assert len(cases) == item['junit']['cases'] == len(proof['collected_nodeids'])
    assert sum(len(c.findall('failure')) for c in cases) == item['junit']['failures']
    assert not list(xml.iter('error')) and not list(xml.iter('skipped'))
    logpath = RUN/item['log']
    pins[str(logpath.relative_to(H4.parent.parent.parent)).replace('\\','/')] = sha(logpath)
    assert logpath.stat().st_size > 0
    assert item['exit'] == proof['pytest_exit'] == gate['exit_status'] == (0 if baseline else 1)
    if baseline:
        assert not proof['failures'] and item['junit']['failures'] == 0
    else:
        assert len(proof['failures']) == item['junit']['failures'] > 0
        assert all(f['when'] == 'call' and f['actual_assertion'] and (
            f['exception_type'] == 'AssertionError' or
            (f['exception_type'] == 'Failed' and f['message'].startswith('DID NOT RAISE'))
        ) for f in proof['failures'])
    total_cases += len(cases)
    failure_count += len(proof['failures'])
    for module,origin in proof['module_origins'].items():
        assert origin['path'].startswith('/work/'), (module,origin)
        path = origin['path'][6:]
        expected = item.get('mutant_sha256') if path == item.get('path') else manifest['files'].get(path)
        assert origin['sha256'] == expected, (module,path)
        origins.setdefault(module,set()).add(origin['sha256'])
    return proof, request


for name, item in result['baselines'].items():
    proof,_ = audit_process(item,True)
    case_sets[name] = sorted(proof['collected_nodeids'])

causes = {
 'K0-1':'Kraken segment falsely assigned to BINANCE; literal venue owner/inverse table assertions fail.',
 'K0-2':'Kraken base quantity falsely CONTRACT_LINEAR; actual Kraken record quantity-unit and segment-size assertions fail.',
 'K0-3':'Kraken hostname dropped from provider regex; four actual host literals yield no SCOPE-URL finding.',
 'K0-4':'sendorder incorrectly read-allowed; native denied-path and exact reviewed read-table assertions fail.',
 'K0-5':'Kraken omitted from AR-MV-INDEP; actual TOML contract set and native seeded import-graph door assertions fail, no Python import error.',
 'K0-6':'Kraken descriptor HMAC replaces HMAC_SHA512; literal descriptor credential tuple fails.',
 'K0-7':'Binance segment guard removed and branch changed; native VEN-1 scanner finds unguarded _host_of and off-venue host refusal witnesses fail.',
 'K0-8':'Kraken trading path regex accepts v3 only; actual v4 sendorder and other-version path literals stop being denied.',
 'K0-9':'Auth api-keys becomes read group; actual create/extra/base paths admitted and exact read-table assertion fails.',
 'KR0R-1':'Private challenge identifiers removed; actual Python attribute/argument/name data produces no SCOPE-STREAM.',
 'KR0R-2':'Whitespace gate suppresses private JSON frames; actual challenge/feed JSON literals produce no SCOPE-STREAM.',
 'KR0R-3':'Python frame-key extraction returns empty; dict/call/subscription challenge and fills witnesses lose SCOPE-STREAM.',
 'KR0R-4':'Segment character validation removed; encoded traversal and percent segment literals become allowed.',
 'KR0R-5':'Doubled separator check removed; signing form api//v3/tickers becomes allowed.',
 'KR0R-6':'Spot funding base removed from path regex; withdrawal/address/funding paths become allowed.',
 'KR0R-7':'Signing mode forced False; private write/signing-form source fixtures yield no SCOPE-STREAM.',
 'KR0R-8':'settlement.py removed from VEN-4 glob list; original literal required-glob assertion fails before later seeded scan loops.',
 'KR0R-10':'fills private feed removed; actual JSON and Python fills frames yield no SCOPE-STREAM.'
}
rows = []
payload_keys = set()
parent_keys = {key(row):row['id'] for row in parent['kill_table']}
assert len(parent_keys) == parent['total_accepted'] == 972
assert len(result['results']) == len(catalogue['mutations']) == 18
by_id = {x['id']:x for x in catalogue['mutations']}
for item in result['results']:
    row = by_id[item['id']]
    assert item['status'] == 'KILLED_CANDIDATE'
    assert item['byte_exact_restored'] and item['whole_private_inventory_restored']
    assert item['path'] == row['path'] and item['base_sha256'] == row['base_sha256'] == manifest['files'][item['path']]
    assert item['mutant_sha256'] == row['candidate_mutant_sha256']
    assert item['primary_nodes'] == row['primary_nodes']
    proof,request = audit_process(item)
    assert sorted(proof['collected_nodeids']) == case_sets[item['baseline']]
    assert all(any(f['nodeid']==p or f['nodeid'].startswith(p+'[') for p in row['primary_nodes']) for f in proof['failures'])
    for name in ['target_before','target_after']:
        assert proof[name]['sha256'] == item['mutant_sha256'] and proof[name]['path'] == '/work/'+item['path']
    src = (BASE/item['path']).read_bytes().decode('utf-8')
    app = row['application']
    if app['scope'] is None:
        fragment = src
    else:
        tree = ast.parse(src)
        selected = [n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name == app['scope']]
        assert len(selected) == 1
        node = selected[0]
        fragment = ''.join(src.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    assert fragment.count(app['old']) == app['expected_matches'] == 1
    changed = fragment.replace(app['old'],app['new'],1)
    mutant = src.replace(fragment,changed,1)
    assert hashlib.sha256(mutant.encode()).hexdigest() == item['mutant_sha256']
    if item['path'].endswith('.py'):
        ast.parse(mutant)
    recovery = read(RUN/item['import_proof'].replace('.imports.json','.recovery.json'))
    assert recovery['id'] == item['id'] and recovery['restored'] and recovery['whole_inventory_restored']
    assert recovery['original_sha256'] == item['base_sha256'] and recovery['mutant_sha256'] == item['mutant_sha256']
    assert sha(RUN/recovery['backup']) == item['base_sha256']
    payload = key(item)
    assert payload not in payload_keys and payload not in parent_keys
    payload_keys.add(payload)
    short = item['id'].removeprefix('H4-KR0-')
    rows.append({'id':item['id'],'origin':row['origin'],'description':row['description'], 'path':item['path'],
                 'base_sha256':item['base_sha256'],'mutant_sha256':item['mutant_sha256'],
                 'target_kind':row['target_kind'],'primary_nodes':item['primary_nodes'],
                 'actual_failures':proof['failures'],'causal_review':causes[short],
                 'actual_target_before':proof['target_before'],'actual_target_after':proof['target_after'],
                 'baseline':item['baseline'],'cases':item['junit'],'log':item['log'],'log_sha256':sha(RUN/item['log']),
                 'raw_status':item['status'],'payload_in_first972':None,'byte_exact_restore':True})

assert len(result['baselines']) == 17 and len(all_pids) == 35
assert {d['id'] for d in superseded['dispositions']} == {'H4-KR0-K0-10','H4-KR0-KR0R-9'}
assert all(d['status']=='SUPERSEDED' and d['credit']==0 for d in superseded['dispositions'])
review = {'status':'INDEPENDENT_NATIVE_RAW_CAUSAL_REVIEW_CLOSED_18_STRICT_ROOT_ACCEPTANCE_PENDING',
          'source_head':result['source_head'],'source_files':1257,'source_unchanged':True,'private_fully_restored':True,
          'bundle_sha256':sha(BUNDLE/'bundle.json'),'catalogue_sha256':sha(HERE/'catalogue.json'),
          'parent_first972_sha256':sha(H4/'acceptance/first972.json'),'actual_physical_trials':18,'actual_strict_assertion_kills':18,
          'baseline_groups_fresh_green':17,'fresh_native_pytest_processes':35,'all_case_executions':total_cases,
          'actual_call_assertion_failures':failure_count,'no_import_collection_setup_errors':True,'payload_duplicates_first972':0,
          'profile':{'name':'gate','max_examples':500},'rows':rows,'zero_credit_supersessions':superseded['dispositions'],
          'pinned_inputs':pins,'issues':[],
          'limitations':['No restored pytest runs were requested/present; byte-exact per-row recovery and full1257 source/private inventories prove restoration.',
                         'K0-5 is an inert TOML metadata fault consumed by native contract/graph tests, not a Python module import.',
                         'KR0R-8 mutates VEN-4 glob data in its actual test module; the original literal tuple assertion fails before later seeded scan loops. No claim those loops ran.',
                         'This covers frozen CEF only; current KR12 edits are outside the tested snapshot. No H4/phase full acceptance.',
                         'Reviewer ran only this offline evidence parser; no tests, project imports, Docker or mutants.'],
          'acceptance_credit_granted_by_reviewer':0}
out=HERE/'mv14-runtime-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'rows':18,'baseline_groups':17,'fresh_processes':35,'case_executions':total_cases,'assertion_failures':failure_count}))
