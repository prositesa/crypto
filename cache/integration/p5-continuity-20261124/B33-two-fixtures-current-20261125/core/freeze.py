"""Exact two-test delta/contract proof and immutable CACHE proposal, no runtime."""
from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json
import shutil
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
author=json.loads((OUT/'AUTHORING.json').read_text(encoding='utf-8'))
BASE=author['base'];paths=author['paths']
checks=json.loads((OUT/'static-01/results.json').read_text(encoding='utf-8'))
assert checks['mypy']==0 and checks['owned_fresh_cache_removed']

def sha(data):return hashlib.sha256(data).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def write(name,value):(OUT/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def segment(text,node):
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])-1
    return ''.join(lines[start:node.end_lineno])
def fn(tree,name):
    matches=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(matches)==1,name
    return matches[0]
def is_assignment(node,name):
    return isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in node.targets)
proofs={};forward=[];inverse=[]
for relative in paths:
    before=(OUT/'before'/relative).read_bytes();after=(OUT/'candidate'/relative).read_bytes()
    assert before==subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==before
    assert checks['files'][relative]=={'sha256':sha(after),'ast':0,'ruff':0,'format':0}
    old,new=before.decode(),after.decode();ot,nt=ast.parse(old),ast.parse(new)
    allowed=set(author['changes'][relative]['scopes'])
    held=[]
    for node in ot.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name not in allowed:
            assert segment(old,node)==segment(new,fn(nt,node.name))
            held.append(node.name)
    old_other=[segment(old,n) for n in ot.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
    new_other=[segment(new,n) for n in nt.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
    assert old_other==new_other
    name=next(iter(allowed));old_case=fn(ot,name);new_case=copy.deepcopy(fn(nt,name))
    if relative.endswith('test_native_paper_service.py'):
        matches=[]
        for node in ast.walk(new_case):
            if isinstance(node,ast.Assert) and isinstance(node.test,ast.Compare) and isinstance(node.test.comparators[0],ast.List):
                target=node.test.comparators[0]
                if [n.value for n in target.elts if isinstance(n,ast.Constant)]==['quiesce_economic','quiesce_economic','stop','quiesce','close']:
                    matches.append(target)
        assert len(matches)==1
        matches[0].elts.pop(0)
        assert dump(old_case)==dump(new_case)
        extra={'only_delta':'one second literal quiesce_economic in exact retirement order; all physical reap, thread/order/SQL/lifetime/error assertions AST exact'}
    else:
        # Locate the genuine future peer event assignment's statement list.
        body=None
        for node in ast.walk(new_case):
            for _,value in ast.iter_fields(node):
                if isinstance(value,list) and any(is_assignment(n,'public_deadline') for n in value):
                    assert body is None
                    body=value
        assert body is not None
        start=next(i for i,n in enumerate(body) if is_assignment(n,'public_deadline'))
        assert isinstance(body[start+1],ast.While)
        removed_wait=body[start:start+2]
        del body[start:start+2]
        start=next(i for i,n in enumerate(body) if is_assignment(n,'future_snapshot'))
        added=body[start:start+8]
        assert len(added)==8 and is_assignment(added[4],'future_stamps') and is_assignment(added[5],'future_clock')
        assert isinstance(added[6],ast.Assert) and isinstance(added[7],ast.Assert)
        del body[start:start+8]
        changed_calls=[n for n in ast.walk(new_case) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='observation' and any(isinstance(a,ast.Name) and a.id=='future_clock' for a in n.args)]
        assert len(changed_calls)==1
        changed_calls[0].args[2]=ast.parse('market_reader.capture_clock()',mode='eval').body
        assert dump(old_case)==dump(new_case)
        old_strings=[n.value for n in ast.walk(old_case) if isinstance(n,ast.Constant) and isinstance(n.value,str) and ('future native market event' in n.value or 'market publication is stale' in n.value)]
        current_strings=[n.value for n in ast.walk(fn(nt,name)) if isinstance(n,ast.Constant) and isinstance(n.value,str) and ('future native market event' in n.value or 'market publication is stale' in n.value)]
        assert old_strings==current_strings
        assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'SystemClock','PaperOperationClock','ManualClock'} for n in ast.walk(removed_wait[1]))
        extra={'original_case_AST_exact_after_removing_only_new_native_receipt_fixture_preconditions_and_clock_argument_binding':True,
            'original_exact_stale_future_refusal_regexes_byte_held':old_strings,
            'maximum_age_source_literal_and_all_old_waits_deadlines_peer_future_offset_and_external_lineage_assertions_held':True,
            'new_boundary':'wait for actual public mark/top receipts using original FUNCTIONAL_NS; send original future peer event; actual current3 receipts asserted at one captured owned operation point before exact future refusal. No receipt/Clock replacement or broadened message.'}
    proofs[relative]={'before_sha256':sha(before),'candidate_sha256':sha(after),'other_functions_byte_exact':held,'all_other_top_level_nodes_byte_exact':True,'active_source_equals_before':True,**extra}
    forward.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative))
    inverse.extend(difflib.unified_diff(new.splitlines(keepends=True),old.splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative))
(OUT/'B33_TWO_FIXTURES.patch').write_text(''.join(forward),encoding='utf-8',newline='')
(OUT/'B33_TWO_FIXTURES.inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='')
replay=OUT/'inverse-proof';replay.mkdir(exist_ok=False)
for relative in paths:
    target=replay/relative;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes((OUT/'before'/relative).read_bytes())
for name,prefix in (('B33_TWO_FIXTURES.patch','candidate'),('B33_TWO_FIXTURES.inverse.patch','before')):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/name)]
    for check_only in (True,False):
        result=subprocess.run([*command[:2],'--check',*command[2:]] if check_only else command,cwd=ROOT,capture_output=True)
        assert result.returncode==0,result.stderr
    for relative in paths:assert (replay/relative).read_bytes()==(OUT/prefix/relative).read_bytes()
write('DELTA-PROOF.json',{'files':proofs,'forward_inverse_applied_only_own_cache_original_bytes_restored':True,'runtime':False})

contract_paths={
 'src/trader/adapters/paper/market.py':['PaperMarket.capture_clock','PaperMarket.observation'],
 'src/trader/sys/service/paper_service.py':['NativePaperService._close','_close_service_execution','_quiesce_service_preview_inputs','_service_quote_inputs'],
 'src/trader/sys/service/paper_execution.py':['NativePaperExecution.__init__','NativePaperExecution.drain','NativePaperExecution._close'],
 'src/trader/sys/service/paper_inputs.py':['NativePaperInputs.collect','NativePaperInputs.quiesce','_RefreshingCollector._capture_native_paper','_NativePorts.refresh'],
 'src/trader/sys/service/paper_financial_source.py':['NativePaperFinancialSource.quiesce_economic'],
}
def named(body,prefix=''):
    for node in body:
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            name=prefix+node.name;yield name,node
            if isinstance(node,ast.ClassDef):yield from named(node.body,name+'.')
inventory={}
for relative,names in contract_paths.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==raw
    text=raw.decode();selected={name:{'line':node.lineno,'end_line':node.end_lineno,'sha256':sha(segment(text,node).encode()),'source':segment(text,node)} for name,node in named(ast.parse(text).body) if name in names}
    assert len(selected)==len(names),(relative,set(names)-set(selected))
    inventory[relative]={'source_sha256':sha(raw),'current_source_held':True,'contracts':selected}
write('READ-CONTRACTS.json',inventory)
receipt=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-B33-REPAIRS-c6652a-CAUSAL-B.stdout.txt')
shutil.copyfile(receipt,OUT/'ORIGINAL-CAUSAL-STDOUT.txt')
raw=receipt.read_text(encoding='utf-8')
start=raw.index('tests/unit/service/test_native_paper_contract_prices.py:985:')
end=raw.index('_ test_genuine_fresh_core_',start)
write('CAUSE-AND-SCOPE.json',{'base':BASE,'original_causal_head':subprocess.check_output(['git','rev-parse','c6652a'],cwd=ROOT,text=True).strip(),
    'original_causal_outcome':'3PASS2FAIL/37.75s; exact cost2 and strict real SQL fresh census already PASS, not rerun by child',
    'receipt_sha256':sha(receipt.read_bytes()),'price_raw_character_span':[start,end],
    'actual_price_failure_direction':'current test expects ^future native market event$; actual original receipt shows earlier stale/other chronology refusal. Do not reverse observed and expected based on a short diff summary.',
    'price_guard_order':'actual PaperMarket requires real snapshot/book/contract, then current monotonic receipt ages, then no future mark/contract event. Existing aged-price control intentionally precedes future test.',
    'service_barriers':'first Source quiesce is execution._close after joining its own facade Tasks; preview.collect still has a distinct scope and can await native account capture/quotes/funding. Service then closes/joins preview collection and runs second Source drain before Hub/clock/runtime providers. This is the current real concurrency order, not isolated extra-cost evidence.',
    'root_ACK':'keep both actual drains under current ordering; exact2 literal expectation with all physical/error/order/thread assertions held; no product reorder/removal without separate lifecycle design/lease',
    'only2current_test_paths':paths,'other4_GREEN_test_files_and_Core_Default_observer_paths':'not edited or rerun',
    'production_clocks_deadlines_age_limits_and_source_guards':'unchanged',
    'current_candidate_runtime':'UNRUN. Root official full preGate then exact2 causal diagnostic decides; no current pass, phase or isolated timing claim.'})
write('SYNC-START.json',{'ordinary_session':86021,'exit':1,'result':'LOCK_HELD','retry_override_break':False})
(OUT/'LESSON.txt').write_text('A malformed future-event control must first satisfy the existing earlier receipt-age boundary using actual fresh producer receipts and the same owned operation point. Keep exact stale/future refusal messages and all original clocks/ages/deadlines. Two calls to one Source drain can protect different ownership intervals: facade Tasks retire before independent preview collection, then Source debt must be drained again before borrowed providers close. Trace actual callsites and concurrent owners before treating duplicate count as wasted work or loosening retirement assertions.\n',encoding='utf-8')
members=[]
for prefix in ('before','candidate','static-01'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('AUTHORING.json','DELTA-PROOF.json','READ-CONTRACTS.json','ORIGINAL-CAUSAL-STDOUT.txt','CAUSE-AND-SCOPE.json','SYNC-START.json','LESSON.txt','B33_TWO_FIXTURES.patch','B33_TWO_FIXTURES.inverse.patch','build.py','prepare.py','freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(members)}
write('MANIFEST.json',{'base':BASE,'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'paths':paths,'path_count':2,'scope':'CACHE_TEST_PROPOSALS_ONLY_NO_PRODUCT_EDITS_OR_RUNTIME','members':inventory})
members.append(OUT/'MANIFEST.json');archive=OUT/'B33-TWO-FIXTURES.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members:assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'manifest_sha256':sha((OUT/'MANIFEST.json').read_bytes()),'patch_sha256':sha((OUT/'B33_TWO_FIXTURES.patch').read_bytes()),'inverse_sha256':sha((OUT/'B33_TWO_FIXTURES.inverse.patch').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'archive_members':len(members),'CRC_all_member_bytes_verified':True,'static_AST_Ruff_format_strict_Mypy':{'files':2,'exit':0},'tracked_source_unchanged':True,'runtime':'UNRUN','other4_GREEN_files_not_edited_or_retested':True,'original_real_clock_external_age_future_physical_order_thread_error_assertions_held':True}
write('DELIVERY.json',delivery);print(json.dumps(delivery))
