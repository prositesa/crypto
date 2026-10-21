"""Final cache-only peer bridge: source/AST + unique211 + functional causal1."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[4]
RUN=ROOT/'.cache/linux-gate/R11-GUARD-BINDING-ORIGINALSOURCE-CAUSAL1/run-0001'
OUT=BASE/'guard-v17-final-cache-peer-01a16039.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())


def main():
    assert not OUT.exists()
    peers={
        'guard-v14-independent-full-ast-peer-01a16039.json':'0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9',
        'guard-v14-source-test-peer-review-01a16039.json':'c64a39e442b2108cfefaea714931a62501e11513c4b8560317a5118224cf9548',
        'guard-v14-terminal-red-peer-01a16039.json':'b1cc41581cd5a11d666c1e191af96ee580ebb5805ff14b34dc3cd38295d3de71',
        'guard-v15-read-review-correction-01a16039.json':'4f188d3b3fe8d6f6954fcabe08476399e024837235e6a5a6911900ebd571b31b',
        'guard-v17-fixture-delta-peer-01a16039.json':'766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea',
        'guard-v17-union211-runtime-peer-01a16039.json':'0650cc177a5c5944a37c60fb304eb516b8229857cd50828483ea607ad7c3b138',
    }
    for name,pin in peers.items():assert sha(BASE/name)==pin,name
    union=read(BASE/'guard-v17-union211-runtime-peer-01a16039.json')
    assert union['unique_union']==211 and union['overlap']==[] and union['actual_repaired_report']['outcomes']=={'passed':159}
    for name,pin in union['input_literal_raw_pins'].items():assert sha(ROOT/name)==pin,name
    paths=[RUN/'run.log',RUN/'summary.json',BASE/'causal1-host-start-v1.json',BASE/'causal1-host-result-v1.json',BASE/'run_causal1_linux_v17.py',BASE/'run_causal1_host_v17.py',BASE/'cache-v17-oldsource-causal1-audit-v1.json',BASE/'candidate-bundle-v17-pinned.json',BASE/'prototype-before-d992815e-v1.json']
    inputs={str(p.relative_to(ROOT)):sha(p) for p in paths}
    assert sha(paths[6])=='6bcb3b4e7ef3b90c0688d86be185bbdcfcae6a4dbfd81580ad1ca10ba84c0d62'
    assert sha(paths[7])=='f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
    assert sha(paths[8])=='00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    start,host=read(paths[2]),read(paths[3]);bundle,freeze=read(paths[7]),read(paths[8])
    assert host['exit']==1 and host['actual968_same2_inventory969_exact_after'] is True and host['start_receipt_sha256']==sha(paths[2])
    assert start['inner_helper_sha256']==sha(paths[4]) and start['host_helper_sha256']==sha(paths[5])
    assert start['image']==union['environment']['image'] and start['bundle_sha256']==sha(paths[7]) and start['freeze_sha256']==sha(paths[8])
    args=start['normal_docker_argv'];assert args[args.index('--memory')+1]=='4g' and args[args.index('--network')+1]=='none' and args[args.index('--user')+1]=='1000:1000'
    # Read-reviewed driver skips all src/ overlays, then verifies every expected work path.
    driver=paths[4].read_text();assert "if name.startswith('src/'):\n            continue" in driver
    text=paths[0].read_bytes().decode('utf-8')
    rows=[line for line in text.splitlines() if line.startswith('GUARD-CAUSAL1-RESULT ')];assert len(rows)==1
    outer=json.loads(rows[0].split(' ',1)[1]);inner=outer['receipt'];canonical=(json.dumps(inner,indent=2)+'\n').encode();assert hashlib.sha256(canonical).hexdigest()==outer['sha256']
    report=inner['pytest_report'];case='tests/unit/ctl/test_native_guard_policy_binding.py::test_valid_math_cannot_donate_a_different_guard_operand[headroom-PAPER]'
    assert inner['pytest_exit']==report['exit_status']==1 and report['outcomes']=={'failed':1} and not report['skips'] and report['deselected']==0
    assert re.findall(r'collected (\d+) item',text)==['1']
    assert re.findall(r'^(tests/\S+) (PASSED|FAILED)\s*$',text,re.MULTILINE)==[(case,'FAILED')]
    assert report['failures']==[{'id':case,'kind':'failed','fingerprint':'e9822b69a8acf0884d25a6c13e0a7a0e62f6d61cec6436b1cd844d524fd6eb8e','lines':['E   Failed: DID NOT RAISE InvalidCommit']}]
    assert case in union['exact_reused52_ids'] and case in union['union_ids']
    assert all(inner['source_stable'].values()) and inner['bundle_sha256']==sha(paths[7]) and inner['freeze_sha256']==sha(paths[8])
    summary=read(paths[1]);assert summary['verdict']=='RED' and summary['steps']['run']['exit']==1
    static_pins={};selected_ruff=[]
    r12,r14,r17=read(BASE/'ruff-v12/receipt.json'),read(BASE/'statics-v14/receipt.json'),read(BASE/'statics-v17/receipt.json')
    b12=read(BASE/'candidate-bundle-v12-positive2.json') if (BASE/'candidate-bundle-v12-positive2.json').exists() else None
    # Raw receipts and exact final-source custody, including intentionally superseded v12 paper RED.
    old5=[name for name in bundle['paths'] if name not in {'src/trader/risk/paper_guard.py','tests/unit/ctl/test_native_guard_policy_binding.py'}]
    for name in old5:
        matched=[r for r in r12['checks'] if r['file']==name];assert len(matched)==4 and all(r['exit']==0 for r in matched)
        index=list(dict.fromkeys(r['file'] for r in r12['checks'])).index(name)
        for row in matched:
            for stream in ['stdout','stderr']:
                p=BASE/f'ruff-v12/{index}-{row["step"]}.{stream}';assert sha(p)==row[f'{stream}_sha256'];static_pins[str(p.relative_to(BASE))]=sha(p)
        original_candidate=BASE/'candidates-v12'/name;assert sha(original_candidate)==bundle['paths'][name]['candidate_sha256']
        selected_ruff.append({'file':name,'receipt':'ruff-v12/receipt.json','exact_final_file_reuse':True})
    for row in [r for r in r14['checks'] if r['file']=='src/trader/risk/paper_guard.py']:
        assert row['exit']==0
        for stream in ['stdout','stderr']:
            p=BASE/f'statics-v14/paper_guard.py-{row["step"]}.{stream}';assert sha(p)==row[f'{stream}_sha256'];static_pins[str(p.relative_to(BASE))]=sha(p)
    selected_ruff.append({'file':'src/trader/risk/paper_guard.py','receipt':'statics-v14/receipt.json','exact_final_file_reuse':True})
    for row in r17['checks']:
        assert row['exit']==0
        step='mypy' if row['step'].startswith('strict-') else row['step']
        for stream in ['stdout','stderr']:
            p=BASE/f'statics-v17/{step}.{stream}';assert sha(p)==row[f'{stream}_sha256'];static_pins[str(p.relative_to(BASE))]=sha(p)
    selected_ruff.append({'file':'tests/unit/ctl/test_native_guard_policy_binding.py','receipt':'statics-v17/receipt.json','exact_final_file_reuse':False})
    m14=read(BASE/'mypy-v14/receipt.json');assert m14['exit']==0 and '--strict' in m14['command'] and m14['stdout']=='Success: no issues found in 7 source files\r\n'
    for stream in ['stdout','stderr']:
        p=BASE/f'mypy-v14/mypy.{stream}';assert sha(p)==m14[f'{stream}_sha256'];static_pins[str(p.relative_to(BASE))]=sha(p)
    for rel in ['ruff-v12/receipt.json','statics-v14/receipt.json','mypy-v14/receipt.json','statics-v17/receipt.json']:
        static_pins[rel]=sha(BASE/rel)
    assert len(freeze['pins'])==968 and len(freeze['shared_memory_pins'])==2
    for name,pin in freeze['pins'].items():assert sha(ROOT/name)==pin,name
    extras=freeze['ignored_extra_file_pins_hash_only_no_config_content'];assert set(extras)=={'.claude/settings.local.json'}
    for name,pin in extras.items():assert sha(ROOT/name)==pin,name
    for name,pin in freeze['shared_memory_pins'].items():assert sha(Path(name))==pin,name
    pruned={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'};inventory=set()
    def refuse(error):raise error
    for folder,dirs,names in os.walk(ROOT,onerror=refuse,followlinks=False):
        dirs[:]=[d for d in dirs if d not in pruned]
        for name in names:
            p=Path(folder)/name;assert stat.S_ISREG(p.lstat().st_mode);inventory.add(p.relative_to(ROOT).as_posix())
    assert inventory==set(freeze['pins'])|set(extras)
    final_pins={}
    for name,row in bundle['paths'].items():assert sha(Path(row['candidate']))==row['candidate_sha256'];final_pins[name]=row['candidate_sha256']
    for name,pin in inputs.items():assert sha(ROOT/name)==pin,name
    result={
        'status':'CLEAR_CACHE_READY_FOR_ACTUAL7_REVIEW',
        'reviewer':'worker_failure_review / 01a16039',
        'raw_source_and_unique211_checked':True,
        'bundle':'candidate-bundle-v17-pinned.json','bundle_sha256':sha(paths[7]),'final7_pins':final_pins,
        'linked_independent_peer_receipts':peers,'causal_and_driver_literal_raw_pins':inputs,'verified_static_raw_pins':static_pins,
        'source_AST':'Read-reviewed current source3. Whole source3/fixture3 AST comparison restores original modules after only precise count-checked declared initial cell/private tuple/inventory/fee association and final guard wiring additions. Original29 initial/native validator/read/control/finalizer/current_reason/financial-anchor functions remain exact except one declared owner-init insertion; _prepare capture/bind only, private Prepared unchanged. Final source3/oldfixtures3 byte-exact v14; final test-only repair has a precise whole-module inverse and89 original asserts preserved as98.',
        'unique211':{'actual_v17_repaired159':159,'exact_AST_and_source_reused_v14_52':52,'disjoint':True,'total_unique_ids':211,'counts_by_module':union['union_counts_by_module'],'claim':'Two documented epochs; no single211 run, no old RED relabel, no full project gate acceptance.'},
        'causal1':{'actual_report':report,'inner_sha256':outer['sha256'],'case':case,'same_case_passes_new_source':True,'original_source3_untouched_only_final_tests4_overlay':True,'kind':'Functional expected original-source RED after genuine derive/evaluate/verify and approval prerequisite; refused-expectation does not raise, no AttributeError/import/collection/setup failure. Establishes sensitivity of this selected source-binding mismatch case, not every mechanism or arbitrary Python attack.'},
        'statics':{'affected7_ruff_and_format_checks':selected_ruff,'strict':'Recorded seven-target shadow strict mypy v14 plus freshly recorded one affected final test v17 against exact final six shadows; raw hashes checked. Follow-imports=silent is explicit. No full-project lint/typecheck claim.'},
        'preservation':{'independent_actual968_named_extra_inventory969_exact_now':True,'independent_same_existing_memory2_exact_now':True,'independent_final_candidate7_exact_now':True,'old_v2_v4_nonclear_and_v14_red_v15_correction_preserved':True,'container_work_before_after_attested_not_direct_post_teardown_inspection':inner['source_stable']},
        'boundaries':['No candidate imports, test/static reruns, source/docs/memory/git/manifest/router/vendor writes or commands were performed by this reviewer; only stdlib local audit and new cache evidence.','Readiness is for root review of actual7 adoption only. Actual copy/commit/sync/tests/full gate remain root-owned and not accepted by this receipt.','No isolated interpreter security against arbitrary FunctionType/closure-cell or coordinated private graph/core metadata rewriting; no caller-created DTO/token/registry authority.','Synthetic financial approval/source-binding evidence does not claim native live temporal/ENTRY authority or product/P4 completion.'],
        'actual_adoption_performed':False,'authoritative_full_gate_accepted':False,'helper_sha256':sha(Path(__file__))
    }
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT),'status':result['status'],'raw_source_and_unique211_checked':True}))


if __name__=='__main__':main()
