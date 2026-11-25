"""Mechanical current-source proof and immutable CACHE packet, no product execution."""
from pathlib import Path
import ast
import copy
import datetime
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
author=json.loads((OUT/'AUTHORING.json').read_text(encoding='utf-8'))
BASE=author['base']
paths=author['paths']
checks=json.loads((OUT/'static-02/results.json').read_text(encoding='utf-8'))
assert checks['mypy']==0 and checks['owned_fresh_cache_removed']
proofs={}

def sha(data): return hashlib.sha256(data).hexdigest()
def write(name,value): (OUT/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def dump(node): return ast.dump(node,include_attributes=False)
def source(text,node):
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])])-1
    return ''.join(lines[start:node.end_lineno])
def find(tree,name):
    matches=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(matches)==1,name
    return matches[0]
def held_shape(text,body,allowed,prefix=''):
    result=[]
    for node in body:
        node_name=getattr(node,'name','')
        name=prefix+(node_name if isinstance(node_name,str) else '')
        if isinstance(node,ast.ClassDef):
            header=copy.deepcopy(node)
            header.body=[]
            result.append(('class-header',name,dump(header)))
            result.extend(held_shape(text,node.body,allowed,name+'.'))
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            if name not in allowed:
                result.append(('held-function',name,source(text,node)))
        elif isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in allowed for t in node.targets):
            continue
        elif isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str) and 'module docstring' in allowed and prefix=='':
            continue
        else:
            result.append(('held-node',node.__class__.__name__,source(text,node)))
    return result

forward=[]
inverse=[]
for relative in paths:
    after=(OUT/'candidate'/relative).read_bytes()
    row=checks['files'][relative]
    assert row=={'sha256':sha(after),'ast':0,'ruff':0,'format':0}
    change=author['changes'][relative]
    if change.get('new'):
        before=b''
        assert not (ROOT/relative).exists()
        origin='/dev/null'
        reverse='/dev/null'
        proofs[relative]={'new':True,'candidate_sha256':sha(after),'static_preparation':row,'runtime':'UNRUN'}
    else:
        before=(OUT/'before'/relative).read_bytes()
        assert before==subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
        assert (ROOT/relative).read_bytes()==before
        old,new=before.decode(),after.decode()
        old_tree,new_tree=ast.parse(old),ast.parse(new)
        allowed=set(change['scopes'])
        old_shape=held_shape(old,old_tree.body,allowed)
        new_shape=held_shape(new,new_tree.body,allowed)
        assert old_shape==new_shape,relative
        proofs[relative]={'before_sha256':sha(before),'candidate_sha256':sha(after),
            'allowed_scopes':sorted(allowed),'all_other_nodes_and_functions_byte_exact':True,
            'held_function_count':sum(row[0]=='held-function' for row in old_shape),
            'active_source_equals_before':True,'static_preparation':row}
        origin='a/'+relative
        reverse='b/'+relative
    forward.extend(difflib.unified_diff(before.decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile=origin,tofile='b/'+relative))
    inverse.extend(difflib.unified_diff(after.decode().splitlines(keepends=True),before.decode().splitlines(keepends=True),fromfile='a/'+relative,tofile=reverse))

# Exact minimal intra-function deltas, rather than only a broad body allowlist.
rel='src/trader/marketdata/state.py'
old_tree=ast.parse((OUT/'before'/rel).read_bytes())
new_tree=ast.parse((OUT/'candidate'/rel).read_bytes())
old_node,new_node=find(old_tree,'invalidate_all'),copy.deepcopy(find(new_tree,'invalidate_all'))
trial=next(n for n in new_node.body if isinstance(n,ast.Try))
added=[n for n in trial.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='_complete']
assert len(added)==1
assert trial.body[-2] is added[0] and isinstance(trial.body[-1],ast.Return)
trial.body.remove(added[0])
assert dump(old_node)==dump(new_node)
proofs[rel]['only_body_delta']='one actual completion after actual epoch/timestamp storage and before return; original abort/finally/clock/data clearing all AST exact'

rel='src/trader/admin/ctl/market_source.py'
old_tree=ast.parse((OUT/'before'/rel).read_bytes())
new_tree=ast.parse((OUT/'candidate'/rel).read_bytes())
new_node=copy.deepcopy(find(new_tree,'_instrument_updates'))
assert isinstance(new_node.body[0],ast.If)
assert ast.unparse(new_node.body[0].test)=='invocation.callsite == \'MarketStateStore.invalidate_all\''
new_node.body.pop(0)
assert dump(find(old_tree,'_instrument_updates'))==dump(new_node)
old_quality,new_quality=find(old_tree,'_quality_updates'),find(new_tree,'_quality_updates')
assert [dump(n) for n in old_quality.body[:3]]==[dump(n) for n in new_quality.body[:3]]
old_receipt=next(n for n in ast.walk(old_quality) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_InvalidationUpdate')
new_receipt=next(n for n in ast.walk(find(new_tree,'_invalidation_updates')) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_InvalidationUpdate')
assert dump(old_receipt)==dump(new_receipt)
def callsitess(tree):
    assignment=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_CALLSITES' for t in n.targets))
    value=next(n for n in ast.walk(assignment) if isinstance(n,ast.Dict))
    return {ast.literal_eval(k):v for k,v in zip(value.keys,value.values,strict=True)}
old_calls,new_calls=callsitess(old_tree),callsitess(new_tree)
assert old_calls.keys()==new_calls.keys()
changed_call='MarketStateStore.invalidate_all'
for name in old_calls:
    if name!=changed_call: assert dump(old_calls[name])==dump(new_calls[name])
assert ast.literal_eval(old_calls[changed_call].elts[-1]) is False
assert ast.literal_eval(new_calls[changed_call].elts[-1]) is True
proofs[rel]['minimal_deltas']=['only invalidation callsite False->True; all other producer routes held','only invalidation branch added to instrument capture; all routine row capture AST held','actual receipt constructor AST identical to original QUALITY capture; existing quality candidate/owner checks held']

rel='src/trader/risk/market_source.py'
old_tree=ast.parse((OUT/'before'/rel).read_bytes())
new_tree=ast.parse((OUT/'candidate'/rel).read_bytes())
new_node=copy.deepcopy(find(new_tree,'_publish'))
added=[n for n in new_node.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='invalidates_instruments' for t in n.targets)]
assert len(added)==1
new_node.body.remove(added[0])
changed=[n for n in new_node.body if isinstance(n,ast.If) and ast.unparse(n.test)=='blocked and (not invalidates_instruments)']
assert len(changed)==1
changed[0].test=ast.Name(id='blocked',ctx=ast.Load())
assert dump(find(old_tree,'_publish'))==dump(new_node)
old_locks=[dump(n) for n in ast.walk(find(old_tree,'_publish')) if isinstance(n,ast.With)]
new_locks=[dump(n) for n in ast.walk(find(new_tree,'_publish')) if isinstance(n,ast.With)]
assert old_locks==new_locks
proofs[rel]['only_body_delta']='do not grant instrument repair for an actual invalidation receipt completion; QUALITY with the same metadata retains original repair behavior'
proofs[rel]['publication_lock_body_AST_exact_no_new_getter_math_or_callback']=True

rel='src/trader/risk/commit_admission.py'
old_tree=ast.parse((OUT/'before'/rel).read_bytes())
new_tree=ast.parse((OUT/'candidate'/rel).read_bytes())
new_node=copy.deepcopy(find(new_tree,'_quality_refusal'))
added=[n for n in new_node.body if isinstance(n,ast.If) and isinstance(n.test,ast.Call) and isinstance(n.test.func,ast.Name) and n.test.func.id=='_market_blocked' and '_SourceFamily.INSTRUMENT' in ast.unparse(n.test)]
assert len(added)==1 and ast.literal_eval(added[0].body[0].value)=='QUALITY_INVALIDATED'
new_node.body.remove(added[0])
assert dump(find(old_tree,'_quality_refusal'))==dump(new_node)
proofs[rel]['only_body_delta']='check actual per-symbol unresolved instrument closure; all old age/invalidation/verdict/listing checks AST exact; routine QUALITY/SERIES ignored'

(OUT/'STORE_INVALIDATION_CURRENTNESS.patch').write_text(''.join(forward),encoding='utf-8',newline='')
(OUT/'STORE_INVALIDATION_CURRENTNESS.inverse.patch').write_text(''.join(inverse),encoding='utf-8',newline='')
replay=OUT/'inverse-proof'
replay.mkdir(exist_ok=False)
for relative in paths:
    if not author['changes'][relative].get('new'):
        target=replay/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes((OUT/'before'/relative).read_bytes())
for patch_name,prefix in (('STORE_INVALIDATION_CURRENTNESS.patch','candidate'),('STORE_INVALIDATION_CURRENTNESS.inverse.patch','before')):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/patch_name)]
    for check_only in (True,False):
        result=subprocess.run([*command[:2],'--check',*command[2:]] if check_only else command,cwd=ROOT,capture_output=True)
        assert result.returncode==0,result.stderr
    for relative in paths:
        expected=OUT/prefix/relative
        if expected.exists(): assert (replay/relative).read_bytes()==expected.read_bytes()
        else: assert not (replay/relative).exists()
write('DELTA-PROOF.json',{'files':proofs,'full_forward_and_inverse_actual_cache_apply_and_byte_restoration':True,'runtime':False})

contract_sources={
    'src/trader_domain/market_source.py':['MarketControlKind','_ProducerInvocation','_InvalidationUpdate','_MarketDelta','_SourceOperations'],
    'src/trader/marketdata/state.py':['Invalidation','MarketStateStore.invalidate_all','MarketStateStore.apply_book_top','MarketStateStore._apply_one_mark'],
    'src/trader/admin/ctl/market_source.py':['BinanceMarketSource._source_begin','BinanceMarketSource._source_complete','BinanceMarketSource._instrument_updates','BinanceMarketSource._quality_updates'],
    'src/trader/risk/market_source.py':['OwnedMarketController._close','OwnedMarketController._publish','_index_blocked','_market_blocked'],
    'src/trader/risk/commit_admission.py':['_quality_refusal','_global_refusal','commit_moment'],
}
contracts={}
def nodes(body,prefix=''):
    for n in body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            key=prefix+n.name
            yield key,n
            if isinstance(n,ast.ClassDef): yield from nodes(n.body,key+'.')
for relative,wanted in contract_sources.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    text=raw.decode()
    tree=ast.parse(text)
    selected={key:{'line':node.lineno,'end_line':node.end_lineno,'sha256':sha(source(text,node).encode()),'source':source(text,node)} for key,node in nodes(tree.body) if key in wanted}
    assert len(selected)==len(wanted),(relative,set(wanted)-set(selected))
    contracts[relative]={'base_sha256':sha(raw),'selected':selected}
write('ACTUAL-PRODUCER-CONTRACTS.json',contracts)
oracle='tests/unit/service/test_native_paper_economic_currentness.py'
oracle_before=subprocess.check_output(['git','show',f'{BASE}:{oracle}'],cwd=ROOT)
assert (ROOT/oracle).read_bytes()==oracle_before
existing={oracle:['test_actual_primary_dispatch_restriction_judges_the_current_root_by_content'],
 'tests/unit/marketdata/test_hub_api.py':['test_invalidate_all_makes_every_symbol_unknown_and_the_feed_is_proven_again','test_public_invalidation_publishes_clock_before_a_throwing_book_restart'],
 'tests/unit/marketdata/test_state_unproven.py':['test_invalidate_all_removes_every_top_mark_and_book_and_every_verdict','test_invalidate_all_counts_and_records_the_reason_and_the_epoch','test_a_fresh_element_reconfirms_a_symbol_after_an_invalidation'],
 'tests/unit/risk/test_commit_admission.py':['test_unmoved_approval_commits','test_quality_must_be_current_and_not_invalidated_since','test_a_price_move_within_the_slippage_cap_commits_and_beyond_it_is_stale']}
inventory={}
for relative,wanted in existing.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    tree=ast.parse(raw)
    names={n.name for n in tree.body if isinstance(n,ast.FunctionDef)}
    assert set(wanted)<=names
    assert (ROOT/relative).read_bytes()==raw
    inventory[relative]={'sha256':sha(raw),'controls':wanted,'unchanged':True,'current_candidate_runtime':'UNRUN; Root official tool chooses complete affected scope'}
write('CONTROL-INVENTORY.json',{'new_cases':[
    'test_actual_invalidation_metadata_quality_and_row_recovery[top]',
    'test_actual_invalidation_metadata_quality_and_row_recovery[mark]',
    'test_routine_instrument_ticks_and_quality_passes_do_not_close_the_source'],
    'new_control_scope':'actual bound native_world Store/controller and calibrated original fixture clock, public producer calls; no fabricated current Root, health/NO_TRADE flag, donor or monkeypatch success',
    'causal_edges':{'omitted_actual_completion':'immediate root receipt absent -> first new lifecycle assertion fails',
        'metadata_opens_instrument':'wildcard no longer blocked -> first new lifecycle assertion fails',
        'QUALITY_invalidation_metadata_keeps_QUALITY_closed':'explicit actual QUALITY PASS is reopened assertion fails',
        'new_quality_alone_repairs_instrument':'instrument blocked assertion fails',
        'fresh_symbol_tick_not_repairing_or_repairs_every_symbol':'BTC repaired/ETH closed assertions fail',
        'dropping_invalidation_stamp_early':'old actual verdict QUALITY_INVALIDATED assertion fails',
        'permanent_historical_stamp_block':'new actual later pass returns its real GLOBAL_NO_TRADE, not temporal invalidation',
        'routine_instrument_close':'ordinary top/mark remains unblocked control fails',
        'omitted_consumer_scope_check':'unchanged actual TX2 oracle and original semantic admission gate remain Root qualification controls'},
    'existing_exact_oracles':inventory,
    'no_current_runtime_or_mutation_execution':True,
    'healthy_whole_feed_recovery':'existing hub_api control supplies real generated feed recovery; new native-world no-feed quality retains actual GLOBAL_NO_TRADE and grants no healthy admission',
    'phase_acceptance':False})
write('STATIC-ATTEMPTS.json',{'first':{'result':'strict Mypy RED2, only new test-helper branch variable reused across ApplyResult/MarkApply; source4 lint/format GREEN','logs':'static-01'},'second':{'result':'strict Mypy GREEN5; unchanged source4 lint/format reused with exact SHA; changed test lint/format GREEN','logs':'static-02'},'no_runtime':True,'fresh_mypy_caches_removed':True})
(OUT/'LESSON.txt').write_text('Publish a real invalidation receipt at the producer boundary that invalidates the data, and keep the data scope closed when publishing metadata. A later QUALITY pass repairs only its own scope; genuine per-symbol data repair and post-invalidation current quality are independent requirements. Routine control=None mark/book updates and QUALITY/SERIES windows never become blanket restrictions. Source completion uses the Store actual timestamp/epoch, existing closed typed delta and fixed controller. Keep test branch variables aligned with actual distinct producer return types; strict Mypy catches that mismatch before Linux.\n',encoding='utf-8')
write('SYNC-START.json',{'one_normal_sync_session':51236,'terminal_exit':1,'result':'LOCK_HELD','retry_override_lock_break':False})
members=[]
for prefix in ('before','candidate','static-01','static-02'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('AUTHORING.json','DELTA-PROOF.json','ACTUAL-PRODUCER-CONTRACTS.json','CONTROL-INVENTORY.json','STATIC-ATTEMPTS.json','LESSON.txt','SYNC-START.json','STORE_INVALIDATION_CURRENTNESS.patch','STORE_INVALIDATION_CURRENTNESS.inverse.patch','build.py','prepare.py','freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(members)}
write('MANIFEST.json',{'base':BASE,'decision':author['decision'],'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'source_paths':paths[:4],'new_test':paths[4],'path_count':len(paths),'scope':'CACHE proposals only; no tracked edit or runtime; Root adoption/integrated source review/official affected Linux gate pending','members':inventory})
members.append(OUT/'MANIFEST.json')
archive=OUT/'STORE-INVALIDATION-CURRENTNESS.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members: z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members: assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'manifest_sha256':sha((OUT/'MANIFEST.json').read_bytes()),'patch_sha256':sha((OUT/'STORE_INVALIDATION_CURRENTNESS.patch').read_bytes()),'inverse_sha256':sha((OUT/'STORE_INVALIDATION_CURRENTNESS.inverse.patch').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'archive_members':len(members),'all_member_CRC_bytes_verified':True,'sources':4,'new_test_cases':3,'AST_Ruff_format_Mypy':5,'all_static_exit_zero':True,'tracked_source_unchanged':True,'economic_currentness_oracle_sha256':sha(oracle_before),'runtime':False}
write('DELIVERY.json',delivery)
print(json.dumps(delivery))
