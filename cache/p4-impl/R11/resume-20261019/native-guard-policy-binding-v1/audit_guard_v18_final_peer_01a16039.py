"""Final local cache peer; AST/compile comparison never executes candidate code."""
import ast
import hashlib
import json
import marshal
import os
import re
import stat
from collections import Counter
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[4]
OUT=BASE/'guard-v18-final-cache-peer-01a16039.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
digest=lambda raw:hashlib.sha256(raw).hexdigest()
read=lambda p:json.loads(p.read_bytes())


def main():
    assert not OUT.exists()
    linked={
        'guard-v2-peer-review-01a16039.json':'479eff67c3ffd7f61c261c10d201dba5d4f08dde53def6df491062ff261c665c',
        'guard-v4-peer-delta-review-01a16039.json':'db37f815ca089acd33ca4aeef994951b3ee4a11d77160b5d24da02cee645bcbb',
        'guard-v13-source-peer-review-01a16039.json':'e20eb0eb6667372d9f563c7fabdce756ce85ddb9c5809b3fad9b81c4bae1b950',
        'guard-v14-independent-full-ast-peer-01a16039.json':'0409b1c5b90fbd92be31008e0be9d0f3ad63de6e02bd628688beb42c797551c9',
        'guard-v14-source-test-peer-review-01a16039.json':'c64a39e442b2108cfefaea714931a62501e11513c4b8560317a5118224cf9548',
        'guard-v14-terminal-red-peer-01a16039.json':'b1cc41581cd5a11d666c1e191af96ee580ebb5805ff14b34dc3cd38295d3de71',
        'guard-v15-read-review-correction-01a16039.json':'4f188d3b3fe8d6f6954fcabe08476399e024837235e6a5a6911900ebd571b31b',
        'guard-v17-fixture-delta-peer-01a16039.json':'766880728b3af76d4ec3a3e7e4fd310da0700de2a917ede8d5950adadc85f2ea',
        'guard-v17-union211-runtime-peer-01a16039.json':'0650cc177a5c5944a37c60fb304eb516b8229857cd50828483ea607ad7c3b138',
        'candidate-bundle-v17-pinned.json':'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8',
        'candidate-bundle-v18-pinned.json':'4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328',
        'candidate-v18-LF-only-full-AST-bytecode-proof-v1.json':'4dc5c5a07299cce6ee0d2c6335e2f248e325b1b916b939d6b60d1331313db870',
        'final-five-ruff-v17/receipt.json':'59844c48070262f598ede8e941bd3b1303ac3c4af2151bc4a91459b475e3adb3',
        'guard-v17-final-five-ruff-provenance-addendum-v1.json':'1472a7c08b733969e24eaddcfddc240ec6dd6910d1c59248e77fada3f395f77e',
        'statics-v18-final-five/receipt.json':'71faa72b96365f3ddf182cfabf4258fb781f93400e6a14d526ba595dd2e5cf6a',
        'cache-v17-oldsource-causal1-audit-v1.json':'6bcb3b4e7ef3b90c0688d86be185bbdcfcae6a4dbfd81580ad1ca10ba84c0d62',
    }
    for name,pin in linked.items():assert sha(BASE/name)==pin,name
    union=read(BASE/'guard-v17-union211-runtime-peer-01a16039.json')
    assert union['unique_union']==211 and union['overlap']==[] and union['actual_repaired_report']['outcomes']=={'passed':159}
    for name,pin in union['input_literal_raw_pins'].items():assert sha(ROOT/name)==pin,name
    old,new=read(BASE/'candidate-bundle-v17-pinned.json'),read(BASE/'candidate-bundle-v18-pinned.json')
    assert set(old['paths'])==set(new['paths']) and len(new['paths'])==7
    syntax={};changed=[]
    for name,row in new['paths'].items():
        p,q=Path(old['paths'][name]['candidate']),Path(row['candidate']);a,c=p.read_bytes(),q.read_bytes()
        assert digest(a)==old['paths'][name]['candidate_sha256'] and digest(c)==row['candidate_sha256']
        assert a.replace(b'\r\n',b'\n')==c and b'\r' not in c
        assert ast.dump(ast.parse(a),include_attributes=True)==ast.dump(ast.parse(c),include_attributes=True)
        filename='<cache-guard-peer>/'+name
        ca=marshal.dumps(compile(a,filename,'exec',dont_inherit=True,optimize=0))
        cc=marshal.dumps(compile(c,filename,'exec',dont_inherit=True,optimize=0));assert ca==cc
        syntax[name]={'v17_raw_sha256':digest(a),'v18_raw_sha256':digest(c),'CRLF_to_LF_only':True,'whole_AST_including_locations_equal':True,'same_host_compile_marshal_bytes_equal_without_execution':True,'compiled_sha256':digest(ca)}
        if a!=c:changed.append(name)
    expected5={'src/trader/risk/memory_store.py','src/trader/admin/ctl/virtual_account.py','tests/unit/ctl/test_native_risk_policy_binding.py','tests/unit/ctl/test_paper_fee_wiring.py','tests/unit/ctl/test_stage_a_wiring.py'}
    assert set(changed)==expected5
    raw_pins={};s18=read(BASE/'statics-v18-final-five/receipt.json');assert s18['all_pass'] is True and len(s18['checks'])==10
    counts=Counter()
    order=list(dict.fromkeys(r['file'] for r in s18['checks']))
    for row in s18['checks']:
        assert row['file'] in expected5 and row['step'] in {'check','format-check'} and row['exit']==0
        assert row['stdin_final_candidate_sha256']==new['paths'][row['file']]['candidate_sha256']
        assert '--fix' not in row['command'] and '--stdin-filename' in row['command']
        counts[row['file']]+=1;index=order.index(row['file'])
        for stream in ['stdout','stderr']:
            p=BASE/f'statics-v18-final-five/{index}-{row["step"]}.{stream}';assert sha(p)==row[f'{stream}_sha256'];raw_pins[str(p.relative_to(BASE))]=sha(p)
    assert counts==Counter({name:2 for name in expected5})
    # The other two files are literally unchanged from their recorded static epochs.
    s14=read(BASE/'statics-v14/receipt.json');s17=read(BASE/'statics-v17/receipt.json')
    assert sha(BASE/'statics-v14/receipt.json')==s18['other_two_raw_static_receipts_reused_exact_bytes']['paper_guard']
    assert sha(BASE/'statics-v17/receipt.json')==s18['other_two_raw_static_receipts_reused_exact_bytes']['new_test']
    for row in [r for r in s14['checks'] if r['file']=='src/trader/risk/paper_guard.py']:
        assert row['exit']==0
        for stream in ['stdout','stderr']:
            p=BASE/f'statics-v14/paper_guard.py-{row["step"]}.{stream}';assert sha(p)==row[f'{stream}_sha256'];raw_pins[str(p.relative_to(BASE))]=sha(p)
    for row in s17['checks']:
        assert row['exit']==0;step='mypy' if row['step'].startswith('strict-') else row['step']
        for stream in ['stdout','stderr']:
            p=BASE/f'statics-v17/{step}.{stream}';assert sha(p)==row[f'{stream}_sha256'];raw_pins[str(p.relative_to(BASE))]=sha(p)
    m14=read(BASE/'mypy-v14/receipt.json');assert m14['exit']==0 and '--strict' in m14['command']
    for stream in ['stdout','stderr']:
        p=BASE/f'mypy-v14/mypy.{stream}';assert sha(p)==m14[f'{stream}_sha256'];raw_pins[str(p.relative_to(BASE))]=sha(p)
    for rel in ['statics-v14/receipt.json','statics-v17/receipt.json','mypy-v14/receipt.json']:raw_pins[rel]=sha(BASE/rel)
    # Functional original-source causal control: read complete terminal raw, not just author verdict.
    run=ROOT/'.cache/linux-gate/R11-GUARD-BINDING-ORIGINALSOURCE-CAUSAL1/run-0001'
    paths=[run/'run.log',run/'summary.json',BASE/'causal1-host-start-v1.json',BASE/'causal1-host-result-v1.json',BASE/'run_causal1_linux_v17.py',BASE/'run_causal1_host_v17.py']
    for p in paths:raw_pins[str(p.relative_to(ROOT))]=sha(p)
    start,host=read(paths[2]),read(paths[3]);assert host['exit']==1 and host['start_receipt_sha256']==sha(paths[2]) and host['actual968_same2_inventory969_exact_after'] is True
    assert start['inner_helper_sha256']==sha(paths[4]) and start['host_helper_sha256']==sha(paths[5])
    assert "if name.startswith('src/'):\n            continue" in paths[4].read_text()
    assert start['image']==union['environment']['image'] and start['bundle_sha256']==linked['candidate-bundle-v17-pinned.json']
    text=paths[0].read_bytes().decode('utf-8');lines=[s for s in text.splitlines() if s.startswith('GUARD-CAUSAL1-RESULT ')];assert len(lines)==1
    outer=json.loads(lines[0].split(' ',1)[1]);inner=outer['receipt'];assert digest((json.dumps(inner,indent=2)+'\n').encode())==outer['sha256']
    report=inner['pytest_report'];case='tests/unit/ctl/test_native_guard_policy_binding.py::test_valid_math_cannot_donate_a_different_guard_operand[headroom-PAPER]'
    assert inner['pytest_exit']==report['exit_status']==1 and report['outcomes']=={'failed':1} and report['deselected']==0 and not report['skips']
    assert re.findall(r'collected (\d+) item',text)==['1'] and re.findall(r'^(tests/\S+) (PASSED|FAILED)\s*$',text,re.MULTILINE)==[(case,'FAILED')]
    assert report['failures']==[{'id':case,'kind':'failed','fingerprint':'e9822b69a8acf0884d25a6c13e0a7a0e62f6d61cec6436b1cd844d524fd6eb8e','lines':['E   Failed: DID NOT RAISE InvalidCommit']}]
    assert case in union['exact_reused52_ids'] and all(inner['source_stable'].values()) and read(paths[1])['verdict']=='RED'
    freeze_path=BASE/'prototype-before-d992815e-v1.json';assert sha(freeze_path)=='00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46';freeze=read(freeze_path)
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
    for name,pin in linked.items():assert sha(BASE/name)==pin,name
    result={
        'status':'CLEAR_CACHE_READY_FOR_ACTUAL7_REVIEW','candidate_epoch':'v18 LF-only','raw_source_and_unique211_checked':True,
        'reviewer':'worker_failure_review / 01a16039','final_bundle_sha256':linked['candidate-bundle-v18-pinned.json'],'final7_raw_pins':{name:r['candidate_sha256'] for name,r in new['paths'].items()},
        'independently_verified17_to18':syntax,'linked_previous_receipts_and_provenance':linked,'verified_static_and_causal_raw_pins':raw_pins,
        'source_and_old_mechanisms':'Read-reviewed source repairs and whole original source3/fixture3 AST with closed count-checked declared exceptions; original29 validator/read/control/finalizer/current_reason/financial-anchor functions exact except one cell init insertion. Initial _prepare capture/bind and private association field only; Prepared and original financial/context/cash/audit/reservation/Memory prepare semantics retained. Whole7 AST including locations and same-host compile code bytes independently equal17 to18 without code execution.',
        'runtime_scope':{'observed_v17_repaired159':159,'observed_v14_52_with_precise_reuse_proof':52,'unique_disjoint_ids':211,'counts_by_module':union['union_counts_by_module'],'runtime211_executed_on_v18':False,'causal1_executed_on_v18':False,'rule':'All actual runtime and causal evidence stays attached to original v14/v17 byte pins. Root explicitly allows LF-only semantic reuse solely for proposing actual18 adoption. No cached18 pytest run or acceptance is inferred.'},
        'causal1':{'case':case,'actual_original_source_report':report,'inner_canonical_sha256':outer['sha256'],'same_case_passes_candidate_runtime17':True,'meaning':'Genuine normal derive/evaluate/independent-verify approval reached failed InvalidCommit-refusal expectation on original source3 with final tests4 only. It is a functional old-source RED, not import/setup/collection error. Demonstrates sensitivity of this one selected binding mismatch, not every code path.'},
        'format_provenance_correction':'The old reused_other5_exact_v12 label was false bytewise (LF versus CRLF). Literal final17 raw format checks were RED5 and remain RED.18 changes only those five line endings. Fresh10 exact-byte Ruff check/format-check PASS18 resolves it; guard and matrix bytes are unchanged and their raw static evidence is reused exactly. No LF-check is relabelled execution on CRLF.',
        'statics_scope':'Fresh10 final18 five-file Ruff/format checks, exact-byte guard/matrix raw static reuse, and recorded strict shadow checks (seven targets14 plus final affected test17) linked; strict semantic reuse follows whole-AST/compile equivalence only. No full-project lint/typecheck acceptance.',
        'preservation':{'independent_actual968_named_extra_inventory969_exact_now':True,'independent_same_existing_memory2_exact_now':True,'old_v2_v4_nonclear_v14_red_v15_correction_v17_format_red_preserved':True,'old_candidate17_kept':True,'container_work_before_after_is_pinned_driver_attestation_not_direct_post_teardown_read':inner['source_stable']},
        'next_required_by_root':'Root-owned actual7 adoption review using18 pins, then actual18 statics7 and complete actual211. Authoritative whole gate and phase completion remain separate. Root17 adoption helpers were prepared and superseded, never run; this peer performs no adoption.',
        'limits':['Cache-only independent local raw/source/AST/compile audit; no candidate code execution/import, tests, statics reruns, vendor/SSH, actual source, docs, memory, git or manifest writes.','No arbitrary FunctionType/closure-cell/full private graph rewrite isolation, caller-created source authority, or native live temporal/ENTRY authority claimed.','raw_source_and_unique211_checked means final18 raw pins plus historical observed unique211 provenance were checked; it does not mean211 tests ran on18.'],
        'actual_adoption_performed':False,'actual_v18_tests_accepted':False,'authoritative_gate_accepted':False,'helper_sha256':sha(Path(__file__))
    }
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT),'status':result['status'],'raw_source_and_unique211_checked':True,'actual18_runtime':False}))


if __name__=='__main__':main()
