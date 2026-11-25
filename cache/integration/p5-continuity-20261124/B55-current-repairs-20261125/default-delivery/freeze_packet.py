from pathlib import Path
from collections import Counter
import ast
import difflib
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = R / '.cache/p5-default-contract-repairs-20261125'
BASE = '002cfda5658c7ac4b1623a4158235f1e00ee79d3'
claim = json.loads((OUT / 'claim-packet.json').read_text())
assert claim['base'] == BASE
allowed = {
    'test_default_paper_execution.py': {'test_detached_request_failure_remains_until_original_close_consumes_it'},
    'test_native_paper_inputs.py': {'test_real_service_close_drains_pending_collection'},
    'test_native_paper_market_refresh.py': {'_change_current_digest', 'test_actual_market_changed_current_digest_refuses_before_full_then_restores', 'test_actual_never_primary_flat_market_pair_rollback_has_no_full_then_restores'},
    'test_native_paper_operating_recovery.py': {'_observe_startup_route', 'test_startup_selector_rejects_incomplete_census_and_post_selection_race_without_fallback'},
    'test_native_paper_primary_effect_receiver.py': {'_synthetic_rollback_then_completion', '_receiver_scenario', 'test_actual_primary_debts_are_refused_and_synthetic_completion_is_durable_and_reverified', 'test_genuine_volatile_publication_before_full_is_judged_by_content'},
    'test_native_paper_read_data.py': {'test_actual_issued_read_still_refuses_each_changed_financial_component', 'test_actual_issued_read_keeps_original_reader_task_ownership_and_result'},
    'test_native_paper_service.py': {'test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph'},
    'test_observe_reserved_not_sent.py': {'_check'},
    'test_paper_runtime.py': {'test_paper_runtime_replaced_original_financial_owner_refuses_source_without_write', 'test_native_configuration_positive_diagnostic_profile'},
}

def functions(tree):
    return {n.name:n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

def asserts(node):
    return Counter(ast.unparse(n) for n in ast.walk(node) if isinstance(n, ast.Assert))

def dump(tree):
    return ast.dump(tree, include_attributes=False)

def outside(value, names):
    tree = ast.parse(value)
    remove = set()
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)) or (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names):
            start = min([n.lineno]+[v.lineno for v in getattr(n,'decorator_list',())])
            remove.update(range(start, n.end_lineno+1))
    return '\n'.join(line for i,line in enumerate(value.splitlines(),1) if i not in remove and line.strip())

paths = []
rows = []
patch = []
for name in claim['leased_test_paths']:
    b = (OUT / 'before' / name).read_bytes()
    assert hashlib.sha256(b).hexdigest() == claim['before_sha256'][name]
    data = subprocess.run(['git','-C',str(R),'show',BASE+':'+name],capture_output=True,check=True).stdout
    assert data == b
    c = (OUT / 'candidate' / name).read_bytes()
    if c == b:
        continue
    filename = Path(name).name
    assert filename in allowed
    old, new = ast.parse(b), ast.parse(c)
    of, nf = functions(old), functions(new)
    changed_names = {n for n in set(of)|set(nf) if n not in of or n not in nf or dump(of[n]) != dump(nf[n])}
    assert changed_names <= allowed[filename]
    deltas = {}
    for function in changed_names:
        a = asserts(of[function]) if function in of else Counter()
        z = asserts(nf[function]) if function in nf else Counter()
        deltas[function] = {'removed_assertions':list((a-z).elements()), 'added_assertions':list((z-a).elements()), 'removed_definition':function not in nf,'new_definition':function not in of}
    for tree in (old,new):
        tree.body = [n for n in tree.body if not isinstance(n,(ast.Import,ast.ImportFrom)) and not (isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in allowed[filename])]
    assert dump(old) == dump(new)
    assert outside(b.decode(),allowed[filename]) == outside(c.decode(),allowed[filename])
    row = {'path':name,'before_sha256':hashlib.sha256(b).hexdigest(),'candidate_sha256':hashlib.sha256(c).hexdigest(),'changed_definitions':sorted(changed_names),'outside_changed_definitions_and_necessary_imports_AST_and_nonblank_bytes_held':True,'assertion_delta':deltas}
    rows.append(row)
    paths.append(name)
    patch.extend(difflib.unified_diff(b.decode().splitlines(True),c.decode().splitlines(True),fromfile='a/'+name,tofile='b/'+name))
assert len(paths)==9
(OUT / 'candidate.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
inverse=[]
for name in paths:
    b=(OUT/'before'/name).read_text(encoding='utf-8');c=(OUT/'candidate'/name).read_text(encoding='utf-8')
    inverse.extend(difflib.unified_diff(c.splitlines(True),b.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
(OUT/'inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n')

gaps = [v for v in claim['cases'] if ('test_default_paper_execution.py' in v['id'] and 'test_detached_request_failure' not in v['id']) or 'test_default_paper_full_path.py' in v['id'] or 'test_native_paper_economic_currentness.py' in v['id']]
assert len(gaps)==6
for row in gaps:
    name,function = row['id'].split('::',1)
    function = function.split('[',1)[0]
    before = (OUT/'before'/name).read_text(encoding='utf-8')
    after = (OUT/'candidate'/name).read_text(encoding='utf-8')
    assert dump(functions(ast.parse(before))[function]) == dump(functions(ast.parse(after))[function])

contracts = {
    'src/trader/sys/service/paper_service.py': ['NativePaperService._close','NativePaperService._close_runtime','NativePaperService.close','_close_service_execution'],
    'src/trader/sys/service/paper_financial_source.py': ['NativePaperFinancialSource._check_flat_market_source','NativePaperFinancialSource._check_unexposed_market_source','_primary_dispatch_restriction'],
    'src/trader/sys/service/paper_clock.py': ['NativePaperClockBundle.native_paper_market_bundle_values'],
    'src/trader/risk/native_paper.py': ['NativePaperRiskRepository.machine_snapshot'],
    'src/trader/store/repos/paper_risk.py': ['PaperRiskRepository.primary_effects_pending','PaperRiskRepository.complete_primary_effect_pending'],
    'src/trader/sys/service/paper_inputs.py': ['_NativePorts.operating','_Operating.operating'],
    'src/trader/risk/commit_admission.py': ['_quality_refusal','current_restriction'],
    'src/trader/marketdata/state.py': ['MarketStateStore.invalidate_all'],
    'src/trader/admin/ctl/market_source.py': ['BinanceMarketSource._source_begin','BinanceMarketSource._quality_updates'],
    'tests/unit/service/test_native_paper_system_journal.py': ['_functional_system_source_error_inputs','_live_setting_peer'],
    'tests/unit/service/test_native_paper_primary_observed.py': ['_prepare_original_primary_for_source_error','_submit_primary_after_setting_as_production'],
}
contract_rows=[]
for name, definitions in contracts.items():
    data=subprocess.run(['git','-C',str(R),'show',BASE+':'+name],capture_output=True,check=True).stdout
    text=data.decode('utf-8');tree=ast.parse(text)
    for definition in definitions:
        nodes=tree.body
        for part in definition.split('.'):
            node,=[n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==part]
            nodes=getattr(node,'body',[])
        source=ast.get_source_segment(text,node)
        assert source is not None
        contract_rows.append({'path':name,'definition':definition,'base_file_sha256':hashlib.sha256(data).hexdigest(),'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'source':source})
(OUT/'source-contracts.json').write_text(json.dumps(contract_rows,indent=2)+'\n',encoding='utf-8')
pending = {
    'status':'ACTUAL_PRODUCT_OR_PRODUCER_GAPS_NOT_TEST_PASSES',
    'original_ids':[v['id'] for v in gaps],
    'all_positive_oracles_AST_held':True,
    'default_composition':'Original default positive service intake actually rejects with exchange/network/withdrawal/AI/DB/liquidity/mapping codes. _NativePorts.operating returns unknown network/degraded/inconsistent/withdrawal facts by design; default AI health is unavailable. Unknown is the correct refusal without an actual producer. Root is checking whether existing actual producers need wiring. No scripted healthy flags, fake READY/approvals, limits or expected-rejection replacement supplied.',
    'quality_currentness':'Actual MarketStateStore.invalidate_all STORE_INVALIDATED control closes INSTRUMENT (*), clears actual store/verdicts, but _InvalidationUpdate is only published on a later QUALITY pass; _quality_refusal currently reads prior quality/last_invalidation and only checks RISK_LISTING blocked. Actual TX2 restriction returns None after true invalidation. Keep real negative oracle and Root owns targeted source repair; do not reject every routine volatile update.',
    'source_edits':'NONE; measured source paths/hunks sent to Root before any source change',
}
(OUT/'pending-gaps.json').write_text(json.dumps(pending,indent=2)+'\n',encoding='utf-8')
lesson='Read actual retirement/resource interfaces before fixture assumptions: one original failure is rethrown unchanged, physical reap does not require deleting retained owner pointers, immutable replay DATA is compared by contents, and supported metadata views need not inventory HTTP fields. Use audited functional waits for non-qualifying profilers. After actual replay controls, retrieve the actual current journal publication and prove identical audited contents; keep all durable/rollback/idempotence/error/Task ownership oracles. Retire only canceled own inprocess forgery subjects. Unknown readiness remains a correct refusal until the genuine producer is connected; preserve positive and real invalidation oracles as explicit unresolved product obligations.\n'
(OUT/'lesson.txt').write_text(lesson,encoding='utf-8')
proof={'base':BASE,'claim':'33cf9d9ae213dad110bcb3e427b0c3c603f7d95b','changed_files':rows,'unchanged_lease_files':[name for name in claim['leased_test_paths'] if name not in paths],'addressed_candidate_reported_ids':14,'pending_genuine_product_ids':6,'runtime':False,'source_files_modified':False,'contract_notes':json.loads((OUT/'change-plan.json').read_text())['changes'],'static':'Ruff/format8 original static01 GREEN, operating static02 GREEN; strict Mypy9 GREEN with pinned current shadows and owned fresh cache removed. Initial direct unprivileged Ruff timeout and two unused operating declarations remain preserved, never relabeled test failures.','dependency_once':'dependency-v1 manifest28d7843d/candidate430d07b5 is immutable earlier helper-only input; final receiver candidate includes that same hunk once.'}
(OUT/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
manifest={'status':'FROZEN_CACHE_TEST_ONLY_STATIC_GREEN_9_FILES_WITH_6_EXPLICIT_PRODUCT_GAPS_NO_RUNTIME','base':BASE,'claim':proof['claim'],'proposed_paths':paths,'leased_paths':claim['leased_test_paths'],'addressed_candidate_reported_ids':14,'pending_genuine_product_ids':6,'source_proof_sha256':hashlib.sha256((OUT/'source-proof.json').read_bytes()).hexdigest(),'patch_sha256':hashlib.sha256((OUT/'candidate.patch').read_bytes()).hexdigest(),'inverse_sha256':hashlib.sha256((OUT/'inverse.patch').read_bytes()).hexdigest(),'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.rglob('*')) if p.is_file() and p.name!='final-delivery.json'},'pending':'Root contextual adoption/one dependency hunk, official tool-selected B plus required A/importers. Six actual product/producer oracles held and not repaired by tests. No runtime/native/phase acceptance.'}
(OUT/'final-delivery.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'manifest':str(OUT/'final-delivery.json'),'manifest_sha256':hashlib.sha256((OUT/'final-delivery.json').read_bytes()).hexdigest(),'changed_files':len(paths),'artifact_count':len(manifest['files']),'pending_product_cases':6,'runtime':False}))
