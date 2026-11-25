from pathlib import Path
import ast
from collections import Counter
from decimal import Decimal as D
import difflib
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='c39ccbd355f1a3addbefb26d859b5259b7bc166a'
packet=json.loads((OUT/'candidates.json').read_text(encoding='utf-8'))

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

def dump(n):
    return ast.dump(n,include_attributes=False)

def definitions(text):
    return {n.name:n for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}

def body_bytes(text,node):
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])
    return ''.join(text.splitlines(keepends=True)[start-1:node.end_lineno])

def outside(text,node):
    lines=text.splitlines(keepends=True)
    return ''.join(lines[:node.lineno-1]+lines[node.end_lineno:])

patch=[];inverse=[];proofs=[]
for row in packet['files']:
    name=row['path']
    raw=git('show',BASE+':'+name)
    old=(OUT/'before'/name).read_text(encoding='utf-8')
    new=(OUT/'candidate'/name).read_text(encoding='utf-8')
    assert raw==old.encode() and hashlib.sha256(raw).hexdigest()==row['before_sha256']
    a,b=definitions(old),definitions(new)
    proof={'path':name,'before_sha256':row['before_sha256'],'candidate_sha256':hashlib.sha256(new.encode()).hexdigest(),'changed':old!=new}
    if name.endswith('test_default_paper_full_path.py'):
        assert old==new
        proof['original_IOC_expiry_and_restart_oracle_bytes_held']=True
    elif name.endswith('test_default_paper_execution.py'):
        helper='_leave_original_restart_row'
        assert a.keys()==b.keys()
        for key in a:
            if key!=helper:
                assert body_bytes(old,a[key])==body_bytes(new,b[key]),key
        assert outside(old,a[helper])==outside(new,b[helper])
        old_assertions=Counter(dump(n) for n in ast.walk(a[helper]) if isinstance(n,ast.Assert))
        new_assertions=Counter(dump(n) for n in ast.walk(b[helper]) if isinstance(n,ast.Assert))
        assert not old_assertions-new_assertions
        original_body=a[helper].body[1].body[0].body
        current_body=b[helper].body[1].body[1:-1]
        assert [dump(n) for n in original_body]==[dump(n) for n in current_body]
        tail=a[helper].body[2:]
        assert [dump(n) for n in tail]==[dump(n) for n in b[helper].body[2:2+len(tail)]]
        proof.update(changed_definitions=[helper],all_other_definitions_bytes_held=True,outside_definition_bytes_held=True,all_original_recovery_assertions_held=sum(old_assertions.values()),original_submit_boundary_and_durable_save_body_AST_identical=True,original_reopen_functions_and_two_passed_positive_bodies_bytes_held=True,sole_acknowledgment='pytest.raises(CancelledError) only around original AsyncExitStack.aclose; all physical returns, job reap, drained errors and first cancelled retirement Task result checked')
    elif name.startswith('src/'):
        helper='_entry_quote_matches'
        assert a.keys()==b.keys()
        assert outside(old,a[helper])==outside(new,b[helper])
        expected=body_bytes(old,a[helper]).replace('if approved.order_kind is OrderKind.MARKET or approved.time_in_force in {\n        TimeInForce.IOC,\n        TimeInForce.FOK,\n    }:', 'if approved.order_kind is OrderKind.MARKET:')
        assert body_bytes(new,b[helper])==expected
        assert dump(a[helper].body[0])==dump(b[helper].body[0])
        assert dump(a[helper].body[1])==dump(b[helper].body[1])
        assert dump(a[helper].body[2].body[0])==dump(b[helper].body[2].body[0])
        proof.update(changed_definitions=[helper],whole_file_inverse_exact=True,GTX_non_cross_body_AST_held=True,MARKET_cross_return_AST_held=True,all_other_source_bytes_held=True)
    else:
        prior='test_price_cap_rounds_inward_and_refuses_opposite_price_outside_it'
        revised='test_price_cap_rounds_inward_and_keeps_non_crossing_ioc_within_it'
        added={
            'test_immediate_limit_keeps_non_crossing_price_for_real_venue_expiry',
            'test_non_crossing_immediate_limit_keeps_directional_slippage_cap',
            'test_non_crossing_immediate_limit_outside_actual_venue_band_is_refused',
            'test_market_quote_matching_still_requires_crossing',
        }
        assert set(b)==(set(a)-{prior})|{revised}|added
        for key in a:
            if key!=prior:
                assert body_bytes(old,a[key])==body_bytes(new,b[key]),key
        # The only former predicate removed is the explicitly superseded mandatory-cross IOC oracle.
        old_assertions=[dump(n) for n in a[prior].body if isinstance(n,ast.Assert)]
        new_assertions=[dump(n) for n in b[revised].body if isinstance(n,ast.Assert)]
        assert old_assertions[:2]==new_assertions[:2]
        assert len(old_assertions)==3
        proof.update(revised_obsolete_oracle=prior,new_name=revised,removed_assertion='result == Refusal(EXCESSIVE_SLIPPAGE) solely because opposite quote is beyond nonmarketable IOC limit',decision='D-P5-IOC-LIMIT-EXPIRY-SEMANTICS-20261125',original_directional_cap_rounding_assertions_AST_held=True,all_other_original_definitions_bytes_held=True,added_definitions=sorted(added),declared_meaningful_parameter_cases=16,unchanged_GTX_equal_and_crossing_negative_cases=4)
    if old!=new:
        patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
        inverse.extend(difflib.unified_diff(new.splitlines(True),old.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
    proofs.append(proof)
(OUT/'candidate.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
(OUT/'inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='\n')
(OUT/'preservation.json').write_text(json.dumps({'base':BASE,'proofs':proofs,'runtime':'UNRUN','review':'Root owns one integrated independent review of actual union, required because source changes'},indent=2)+'\n',encoding='utf-8')

subjects={
    'src/trader/sys/service/paper_service.py':['_observed','NativePaperService._close','NativePaperService.close','_close_service_execution'],
    'src/trader/sys/service/paper_execution.py':['NativePaperExecution._retain','NativePaperExecution.drain','NativePaperExecution._close'],
    'src/trader_domain/exec_plan.py':['_entry_quote_matches','_dispatch_price','cap_price','_build_dispatch'],
    'src/trader_domain/risk_verdict.py':['ApprovedOrderIntent._identity_problems','ApprovedOrderIntent._provenance_problems'],
    'tests/unit/service/test_default_paper_execution.py':['_actual_retirement_returns','_stop_original_primary_boundary'],
    'tests/unit/service/test_native_paper_order_records.py':['_declared_native_book','_DeclaredNativeBook.top'],
}
contracts=[]
for name,keys in subjects.items():
    raw=git('show',BASE+':'+name);text=raw.decode();tree=ast.parse(text)
    excerpts=[]
    for key in keys:
        body=tree.body
        for segment in key.split('.'):
            node=next(n for n in body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==segment)
            body=node.body
        excerpts.append({'subject':key,'line':node.lineno,'end_line':node.end_lineno,'source':body_bytes(text,node)})
    contracts.append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'excerpts':excerpts})
for path,anchors in {
    'src/trader/risk/paper_guard.py':['(decimal(15), decimal(25), decimal(30), decimal(20), decimal(20))'],
    'tests/unit/ctl/test_market_loopback_hub.py':['"p": "82786.24"'],
}.items():
    raw=git('show',BASE+':'+path);lines=raw.decode().splitlines();excerpts=[]
    for anchor in anchors:
        index=next(i for i,line in enumerate(lines) if anchor in line)
        excerpts.append({'line':index+1,'source':'\n'.join(lines[max(0,index-2):index+3])})
    contracts.append({'path':path,'before_sha256':hashlib.sha256(raw).hexdigest(),'excerpts':excerpts})
name='tests/unit/binance_market/rest_data/depth_btcusdt_l100.json';raw=git('show',BASE+':'+name);book=json.loads(raw)
bid,ask=D(book['bids'][0][0]),D(book['asks'][0][0]);limit,mark,tick,bps=D(82760),D('82786.24'),D('0.1'),D(15)
cap=(mark*(1+bps/D(10000))//tick)*tick
assert limit<ask and limit<cap
contracts.append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'bid':str(bid),'ask':str(ask)})
arithmetic={'limit':str(limit),'actual_stable_peer_bid':str(bid),'actual_stable_peer_ask':str(ask),'native_mark':str(mark),'cap_bps':str(bps),'tick':str(tick),'rounded_BUY_cap':str(cap),'ask_minus_limit_usd':str(ask-limit),'ask_gap_bps':str((ask-limit)/ask*10000),'cause':'Price 82760 is within unchanged cap and band; source wrongly refused noncross IOC/FOK regardless of distance. Moving limit one tick below ask would still fail original crossing predicate; making it marketable would destroy original expiry subject.','corrected_behavior':'Permit original nonmarketable LIMIT IOC/FOK through unchanged clipped price and quantity to actual venue; expiry is judged by original E2E test, not assigned here.'}
(OUT/'contracts.json').write_text(json.dumps({'base':BASE,'contracts':contracts,'IOC_arithmetic':arithmetic},indent=2)+'\n',encoding='utf-8')

references=[]
for path,keys in {
    'C:/Python314/Lib/asyncio/futures.py':['Future._make_cancelled_error','Future.result'],
    'C:/Python314/Lib/asyncio/tasks.py':['shield'],
}.items():
    raw=Path(path).read_bytes();text=raw.decode();tree=ast.parse(text);excerpts=[]
    for key in keys:
        body=tree.body
        for part in key.split('.'):
            node=next(n for n in body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part)
            body=node.body
        excerpts.append({'subject':key,'line':node.lineno,'end_line':node.end_lineno})
    references.append({'path':path,'sha256':hashlib.sha256(raw).hexdigest(),'subjects':excerpts})
(OUT/'cancellation-custody.json').write_text(json.dumps({'native_primary_source':'https://raw.githubusercontent.com/python/cpython/3.14/Modules/_asynciomodule.c','native_C_anchors':{'679-687':'First cancellation-result retrieval transfers stored exception and clears its slot.','2971-2980':'A Task exiting with CancelledError stores that exception before cancellation.'},'local_stdlib':references,'actual_service_sequence':'Service creates retirement Task once. shield inner-cancel path cancels outer Future without consuming inner result. _observed skips cancelled Tasks. Fixture acknowledges only scoped aclose outer CancelledError, proves all original physical retirement and empty ledger, then reads inner retirement.result once to compare exact original drained error. It does not compare shield outer identity or repeat cancelledTask result.','original_boundary_exception':'No identity claimed between monitor-raised cancellation and gather-generated cancellation result. Error identity is the actual sole drained error raised by Service._close after reap, not an invented exception.','runtime':'UNRUN; native C contract and real product/fixture source read, no product tests on Windows'},indent=2)+'\n',encoding='utf-8')
(OUT/'lesson.txt').write_text('A retained cancellation may exit a singleton service retirement as CancelledError rather than ExceptionGroup after physical reap. Scope the test acknowledgment to original teardown and compare only the first cancelled-Task result against its actual drained error after physical cleanup; shield outer cancellation and repeated result calls do not promise identity. A nonmarketable LIMIT IOC/FOK is a valid expiry subject: retain price, approved worst, cap, tick and venue bands and let the original venue decide fill/expiry. Requiring crossing for LIMIT IOC/FOK incorrectly refused the original E2E expiry path; MARKET crossing and GTX noncross policies remain.\n',encoding='utf-8')
ruff1=json.loads((OUT/'static01/ruff.json').read_text(encoding='utf-8'));ruff2=json.loads((OUT/'static02/ruff.json').read_text(encoding='utf-8'));mypy=json.loads((OUT/'static02/mypy-result.json').read_text(encoding='utf-8'))
assert all(row['ruff_exit']==0 for row in ruff2) and mypy['exit']==0 and mypy['current_source_unchanged']
source_row=next(r for r in ruff1 if r['path'].startswith('src/'))
assert source_row['ruff_exit']==0 and source_row['candidate_sha256']==next(p['candidate_sha256'] for p in proofs if p['path'].startswith('src/'))
files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.rglob('*')) if p.is_file() and p.name!='manifest.json'}
manifest={'status':'FROZEN_CACHE_SOURCE1_TEST2_STATIC_GREEN_RUNTIME_UNRUN','base':BASE,'decision':'D-P5-IOC-LIMIT-EXPIRY-SEMANTICS-20261125','proposed_changed_paths':[p['path'] for p in proofs if p['changed']],'proofs':proofs,'source_hunk':'Only _entry_quote_matches no longer mandates crossing for LIMIT IOC/FOK; all other source bytes unchanged.','static':'Ruff3 PASS; strict Mypy3 PASS. Source Ruff reused unchanged; two concrete typing fixes rechecked only affected test files.','runtime':'UNRUN. Root owns changed-case causal run, tool-selected importer scope, same integrated review, full gates/native acceptance/final train. Prior two positive passes not rerun by author.','patch_sha256':hashlib.sha256((OUT/'candidate.patch').read_bytes()).hexdigest(),'inverse_sha256':hashlib.sha256((OUT/'inverse.patch').read_bytes()).hexdigest(),'files':files}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'manifest':str(OUT/'manifest.json'),'sha256':hashlib.sha256((OUT/'manifest.json').read_bytes()).hexdigest(),'files':len(files),'patch_sha256':manifest['patch_sha256'],'proofs':proofs},indent=2))
