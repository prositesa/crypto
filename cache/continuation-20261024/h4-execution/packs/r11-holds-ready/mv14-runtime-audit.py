"""Independent review of two native recovered-original portfolio mutants; no execution."""
import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4=BASE/'h4-execution';OUT=H4/'packs/r11-holds-ready';RUN=H4/'runs/R11-HOLDS-READY';BUNDLE=H4/'bundles/R11-HOLDS-READY'
SOURCE=BASE/'linux-archives/P4-H4-041-BOUNDARY/source'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(raw):return hashlib.sha256(raw).hexdigest()
def matches(a,b):return a==b or a.startswith(b+'[')
pack=read(OUT/'catalogue.json');bundle=read(BUNDLE/'bundle.json');manifest=read(BUNDLE/'source-manifest.json')
rpath=RUN/'results.json';rhash=sha(rpath);r=read(rpath);host=read(RUN/'host-request.json')
files=manifest['files'];assert len(files)==1257
assert pack['source_head']==manifest['head']==r['source_head']=='cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert r['bundle_sha256']==host['bundle_sha256']==sha(BUNDLE/'bundle.json')
assert r['catalogue_sha256']==host['catalogue_sha256']==sha(BUNDLE/'catalogue.json')==sha(OUT/'catalogue.json')
assert all(sha(BUNDLE/n)==pin for n,pin in bundle['harness_sha256'].items())
assert r['status']=='COMPLETED_NEEDS_PRIMARY_REVIEW' and r['summary']=={'KILLED_CANDIDATE':2}
assert r['completed_selected_rows'] and r['source_unchanged'] and r['private_fully_restored']
assert host['source_files_before']==r['private_postinstall_inventory']==files
assert len(pack['mutations'])==len(r['results'])==2 and len(r['baselines'])==1
assert sorted(row['origin']['row_index'] for row in pack['mutations'])==[338,339]
baseline=next(iter(r['baselines'].values()))
assert baseline['status']=='BASELINE_PASS'
trials={x['id']:x for x in r['results']}
legacy_path=Path(pack['mutations'][0]['legacy_table']['path']);legacy=read(legacy_path)
assert sha(legacy_path)==pack['mutations'][0]['legacy_table']['sha256']
frozen_v5a=H4/'packs/r11-reviewed/extension-v5a/catalogue.json';frozen_pin=sha(frozen_v5a)
frozen_rows={x['id']:x for x in read(frozen_v5a)['mutations']}
sources={};definitions={}
def definition(path,qualified):
    if path not in sources:
        raw=(SOURCE/path).read_bytes();assert digest(raw)==files[path]
        sources[path]=raw.decode('utf-8')
    node=ast.parse(sources[path])
    for part in qualified.split('.'):
        nodes=[x for x in node.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name==part]
        assert len(nodes)==1,(path,qualified)
        node=nodes[0]
    definitions[path+'::'+qualified]={'file_sha256':files[path],'line':node.lineno,'end_line':node.end_lineno,
         'ast_sha256':digest(ast.dump(node,include_attributes=False).encode()),'source_sha256':digest(ast.get_source_segment(sources[path],node).encode())}
    return node
cause_reviews=[]
phases=[('baseline',baseline,files['src/trader/risk/portfolio.py'],False)]
for row in pack['mutations']:
    trial=trials[row['id']];old=frozen_rows[row['id']]
    assert old['status']=='BLOCKED' and old['primary_nodes']==[]
    assert all(row[k]==old[k] for k in ('origin','application','tests','path','base_sha256','candidate_mutant_sha256'))
    historical=row['primary_mapping_authority']
    assert row['primary_nodes']==historical['actual_historical_failed_nodes']
    assert historical['original_empty_primary_nodes_preserved_in_frozen_overlay']==[]
    logpath=Path(historical['raw_log_path']);assert sha(logpath)==historical['raw_log_sha256']
    old_test=Path(historical['historical_test_path']);now_test=Path(historical['current_test_path'])
    assert sha(old_test)==sha(now_test)==historical['current_and_historical_test_module_sha256']==files['tests/unit/risk/test_portfolio.py']
    history_log=logpath.read_text(encoding='utf-8')
    assert all('FAILED '+node in history_log for node in row['primary_nodes'])
    for reference in row['primary_causal_review']['references']:
        path,name=reference['selector'].split('::',1);node=definition(path,name)
        assert definitions[path+'::'+name]['ast_sha256']==reference['definition_ast_sha256']
    node=definition(row['path'],row['application']['scope']);contents=sources[row['path']]
    lines=contents.splitlines(keepends=True);body=''.join(lines[node.lineno-1:node.end_lineno]);app=row['application']
    assert body.count(app['old'])==1
    mutated=''.join(lines[:node.lineno-1])+body.replace(app['old'],app['new'],1)+''.join(lines[node.end_lineno:])
    assert digest(mutated.encode())==row['candidate_mutant_sha256']==trial['mutant_sha256']
    assert trial['status']=='KILLED_CANDIDATE' and trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
    assert row['recheck_restored'] is True and trial['restored_recheck']['status']=='BASELINE_PASS'
    failures=trial['proof']['failures']
    assert len(failures)==(1 if row['origin']['row_index']==338 else 2)
    assert all(x['when']=='call' and x['actual_assertion'] and x['exception_type'] in ('AssertionError','Failed') for x in failures)
    assert all(any(matches(x['nodeid'],p) for p in row['primary_nodes']) for x in failures)
    assert all(any(matches(x['nodeid'],p) for x in failures) for p in row['primary_nodes'])
    assert all(not any(token in x['longrepr'] for token in ('ModuleNotFoundError','ImportError:','SyntaxError:','INTERNALERROR','Error collecting')) for x in failures)
    primary=next(x for x in failures if x['exception_type']=='AssertionError')
    assert '>       assert metrics == _oracle(case[1], own, scope)' in primary['longrepr']
    assert "'BTC': Decimal('1.30000000')" in primary['longrepr'] and "'ETH': Decimal('0.30000000')" in primary['longrepr']
    if row['origin']['row_index']==338:
        assert "stress=Decimal('32.50000000')" in primary['longrepr']
        causal='Configured clusters replace graph clusters: native exposure labels collapse ETH/SOL/XRP into BTC and cluster risk becomes BTC1.3 instead of ETH0.3/XRP1. Stress remains32.5, isolating the cluster-only substitution.'
    else:
        assert "stress: Decimal('117.00000000') != Decimal('32.50000000')" in primary['longrepr']
        refusal=next(x for x in failures if x['exception_type']=='Failed')
        assert refusal['message']=='DID NOT RAISE BookError' and '>       with pytest.raises(BookError) as refused:' in refusal['longrepr']
        causal='All configured terms replace graph terms: stress0.9 produces native117 instead of graph0.25 native32.5 and also collapses clusters. Missing-XRP graph moves are masked by configured moves, so original BookError context genuinely reports DID NOT RAISE.'
    cause_reviews.append({'id':row['id'],'original_row_index':row['origin']['row_index'],'mapping_authority':historical,
       'actual_named_failures':[{'nodeid':x['nodeid'],'when':x['when'],'exception_type':x['exception_type'],'actual_assertion':x['actual_assertion'],
                                 'message':x['message'],'longrepr_sha256':digest(x['longrepr'].encode())} for x in failures],
       'causal_review':causal,'mutant_sha256':trial['mutant_sha256'],'byte_and_whole_private_restore':True,
       'historical_kill_donated_as_current_credit':False,'current_native_kill_qualifies_independent_review':True})
    phases.extend([(row['id'],trial,trial['mutant_sha256'],True),(row['id']+'-restored',trial['restored_recheck'],row['base_sha256'],False)])

for path,qs in {'src/trader/risk/inputs.py':['RiskCollector.collect_book','_collected_book_terms'],
                'tests/unit/risk/test_collector.py':['_held_case','_book_stage_a','_book_graph'],
                'tests/unit/risk/test_portfolio.py':['_metrics','_oracle']}.items():
    for q in qs:definition(path,q)
phase_reviews=[];nodes=None;settings=None;pids=[]
for label,trial,target_hash,is_mutant in phases:
    paths={k:RUN/trial[v] for k,v in [('log','log'),('proof','import_proof'),('gate','gate_report'),('xml','junit_file')]}
    request_path=paths['proof'].with_name(paths['proof'].name.removesuffix('.imports.json')+'.request.json')
    request=read(request_path);proof=read(paths['proof']);gate=read(paths['gate'])
    assert proof==trial['proof'] and gate==trial['gate']
    assert trial['exit']==proof['pytest_exit']==gate['exit_status']==(1 if is_mutant else 0)
    assert not trial['unexpected_live_processes'] and not proof['integrity_errors']
    assert proof['configured'] and proof['finished'] and proof['platform']=='linux' and proof['machine']=='x86_64' and proof['version']=='3.14.8'
    assert proof['profile']=={'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}
    assert proof['hash_seed']=='1' and proof['utf8_mode']==1 and proof['cwd']=='/work'
    assert proof['bytecode_before_imports']==proof['bytecode_after_tests']==[]
    if nodes is None:nodes=proof['collected_nodeids'];settings=proof['effective_test_settings']
    assert nodes==proof['collected_nodeids'] and settings==proof['effective_test_settings'] and len(nodes)==len(set(nodes))==9
    pids.append(proof['pid']);assert proof['pid']==trial['pid']
    expected=dict(files);expected['src/trader/risk/portfolio.py']=target_hash
    assert request['expected_private_inventory']==expected
    assert request['target']['sha256']==proof['source_target']['sha256']==target_hash
    assert request['targets']==['tests/unit/risk/test_portfolio.py']
    assert all(t['path']=='/work/src/trader/risk/portfolio.py' and t['sha256']==target_hash for t in (proof['target_before'],proof['target_after']))
    for when in ('module_origins_before','module_origins'):
        for origin in proof[when].values():
            assert origin['path'].startswith('/work/') and expected[origin['path'].removeprefix('/work/')]==origin['sha256']
    tree=ET.parse(paths['xml']).getroot();cases=list(tree.iter('testcase'))
    assert len(cases)==9 and not any(c.findall('error') or c.findall('skipped') for c in cases)
    assert sorted(c.attrib['classname'].replace('.','/')+'.py::'+c.attrib['name'] for c in cases)==sorted(nodes)
    failures=[c for c in cases if c.findall('failure')]
    assert len(failures)==len(proof['failures'])==trial['junit']['failures']
    assert gate['deselected']==0 and not gate['skips']
    assert gate['outcomes']==({'failed':len(failures),'passed':9-len(failures)} if is_mutant else {'passed':9})
    if not is_mutant:assert not failures and not proof['failures']
    paths['request']=request_path
    phase_reviews.append({'phase':label,'native_pid':proof['pid'],'actual_cases':9,'actual_assertion_failures':len(failures),
       'errors_collection_skips':0,'profile':proof['profile'],'effective_test_settings':proof['effective_test_settings'],
       'actual_native_module_origins':len(proof['module_origins']),'origins_target_and_full1257_request_inventory_exact':True,
       'raw_artifacts_sha256':{p.name:sha(p) for p in paths.values()}})
assert len(set(pids))==len(pids)==5
launcher_path=H4/'launchers/R11-HOLDS-READY-result.json';launcher=read(launcher_path);assert launcher['exit']==0
assert sha(frozen_v5a)==frozen_pin and sha(rpath)==rhash
receipt={'schema':'h4-r11-two-recovered-original-runtime-review-v1','status':'CLOSED_TWO_ACTUAL_NATIVE_CAUSAL_ASSERTION_KILLS_WITH_RESTORED_GREENS',
 'source_head':r['source_head'],'source_files':1257,'bundle_sha256':r['bundle_sha256'],'catalogue_sha256':r['catalogue_sha256'],
 'counts':{'actual_mutants':2,'distinct_complete_faults':2,'native_processes':5,'baseline_pass':9,'restored_pass':18,
           'mutant_case_executions':18,'actual_call_assertion_failures':3,'errors_collection_skips':0,'named_primary_functions':2},
 'causal_reviews':cause_reviews,'phases':phase_reviews,'native_producer_and_fixture_source_refs':definitions,
 'selector_mapping':'Original338/339 tests/unit/risk/test_portfolio.py module selection preserved. Exact named primary failures recovered from hash-pinned historical logs and byte-identical old/current test module; no invented selector, new test, rename or donated historical kill.',
 'frozen_v5a_hold_metadata_unchanged':{'path':str(frozen_v5a),'sha256':frozen_pin,'old_primary_lists_remain_empty_there':True},
 'source_and_private_restored':{'native_source_unchanged':True,'native_private_fully_restored':True,'all1257_host_and_private_base_match_manifest':True,
                              'each_target_byte_exact_and_whole_private_inventory_restore':True},
 'resources':{'per_test_timeout':host['per_test_timeout'],'pack_timeout':host['pack_timeout'],'network':host['network'],'image_id':host['image_id']},
 'launcher_exit':0,'raw_result_sha256_unchanged':rhash,'evidence_sha256':{str(p):sha(p) for p in (BUNDLE/'bundle.json',BUNDLE/'source-manifest.json',BUNDLE/'catalogue.json',RUN/'host-request.json',launcher_path)},
 'acceptance_authority':'Root decides bounded acceptance and global full-payload de-duplication; full H4/phase remains open.',
 'native_mutants_tests_project_imports_Docker_started_by_reviewer':0,'prior_artifacts_changed':False,'full_H4_acceptance':False,'phase_acceptance':False}
target=OUT/'mv14-runtime-review.json';target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':receipt['status'],'counts':receipt['counts'],'receipt_sha256':sha(target)}))
