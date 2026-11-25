"""Freeze sole-file external peer repair and actual numeric/source cause proof."""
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

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');OUT=Path(__file__).resolve().parent
author=json.loads((OUT/'AUTHORING.json').read_text(encoding='utf-8'))
BASE=author['base'];REL=author['paths'][0]
before=(OUT/'before'/REL).read_bytes();after=(OUT/'candidate'/REL).read_bytes()
assert before==subprocess.check_output(['git','show',f'{BASE}:{REL}'],cwd=ROOT)
assert (ROOT/REL).read_bytes()==before
static=json.loads((OUT/'static-01/results.json').read_text(encoding='utf-8'))
assert static['mypy']==0 and static['owned_fresh_cache_removed']
assert static['files'][REL]=={'sha256':hashlib.sha256(after).hexdigest(),'ast':0,'ruff':0,'format':0}

def sha(data):return hashlib.sha256(data).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def write(name,value):(OUT/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def segment(text,node):
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[n.lineno for n in getattr(node,'decorator_list',[])])-1
    return ''.join(lines[start:node.end_lineno])
def fn(tree,name):
    found=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(found)==1,name
    return found[0]

old,new=before.decode(),after.decode();ot,nt=ast.parse(old),ast.parse(new)
name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
allowed={name,'_align_peer_book_tops'};held=[]
for node in ot.body:
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name not in allowed:
        assert segment(old,node)==segment(new,fn(nt,node.name))
        held.append(node.name)
old_other=[segment(old,n) for n in ot.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Import,ast.ImportFrom))]
new_other=[segment(new,n) for n in nt.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Import,ast.ImportFrom)) and not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='BBO' for t in n.targets))]
assert old_other==new_other
old_imports=[dump(n) for n in ot.body if isinstance(n,(ast.Import,ast.ImportFrom))]
new_import_nodes=[n for n in nt.body if isinstance(n,(ast.Import,ast.ImportFrom))]
extra=[n for n in new_import_nodes if isinstance(n,ast.ImportFrom) and n.module=='tests.unit.binance_market.rest_support']
assert len(extra)==1 and [n.name for n in extra[0].names]==['raw_body']
assert [dump(n) for n in new_import_nodes if n not in extra]==old_imports

old_align=fn(ot,'_align_peer_book_tops');new_align=copy.deepcopy(fn(nt,'_align_peer_book_tops'))
tests=[n for n in ast.walk(new_align) if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and isinstance(n.test.ops[0],ast.In)]
assert len(tests)==1
tests[0].test=ast.parse('document["stream"] == "!bookTicker"',mode='eval').body
assert dump(old_align)==dump(new_align)

old_case=copy.deepcopy(fn(ot,name));new_case=copy.deepcopy(fn(nt,name))
# Delete exactly the failed polling addition from old AST, never an old oracle.
polls=0
for node in ast.walk(old_case):
    for _,value in ast.iter_fields(node):
        if isinstance(value,list):
            for index,item in enumerate(value):
                if isinstance(item,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='public_deadline' for t in item.targets):
                    assert isinstance(value[index+1],ast.While)
                    del value[index:index+2];polls+=1;break
assert polls==1
external=fn(new_case,'external_frame')
branches=[n for n in external.body if isinstance(n,ast.If) and ast.unparse(n.test)=='name == BBO']
assert len(branches)==1
external.body.remove(branches[0])
added_routes=0
for node in ast.walk(new_case):
    for _,value in ast.iter_fields(node):
        if isinstance(value,list):
            for item in list(value):
                if isinstance(item,ast.Expr) and isinstance(item.value,ast.Call) and isinstance(item.value.func,ast.Attribute) and item.value.func.attr=='respond' and any(isinstance(a,ast.Constant) and a.value=='/fapi/v1/ticker/bookTicker' for a in item.value.args):
                    value.remove(item);added_routes+=1
assert added_routes==1
assert dump(old_case)==dump(new_case)
assert 'public_deadline' not in new
assert [dump(n) for n in ast.walk(old_case) if isinstance(n,ast.Await)]==[dump(n) for n in ast.walk(new_case) if isinstance(n,ast.Await)]
helper=fn(nt,'_book_ticker_snapshot')
loops=[n for n in helper.body if isinstance(n,ast.For)]
assert len(loops)==1 and len(loops[0].body)==1
selection=loops[0].body[0]
assert isinstance(selection,ast.If) and ast.unparse(selection.test)=="row['symbol'] == BTC.symbol"
assert len(selection.body)==1 and isinstance(selection.body[0],ast.Expr)
update=selection.body[0].value
assert isinstance(update,ast.Call) and ast.unparse(update.func)=='row.update'
assert [n.arg for n in update.keywords]==['lastUpdateId','bidPrice','bidQty','askPrice','askQty','time']
assert ast.unparse(update.keywords[0].value)=='BOOK_BASE'
assert ast.unparse(update.keywords[-1].value)=='now_ms'
write('DELTA-PROOF.json',{'base':BASE,'before_sha256':sha(before),'candidate_sha256':sha(after),
    'all_other_functions_byte_exact':held,'all_other_top_nodes_exact_except_BBO_and_raw_body_import':True,
    'entire_existing_lifecycle_test_AST_exact_after_removing_only_old_failed_poll_and_new_external_BBO_branch_and_HTTP_route':True,
    'original_aged_future_exact_errors_actual3receipt_ages_owned_clock_limits_lineage_durable_and_retirement_assertions_held':True,
    'no_new_await_wait_timer_watcher_polling_or_deadline':True,
    'old_unsuccessful_public_deadline_and_loop_removed':True,
    'align_helper_only_extends_same_actual_depth_counter_to_watched_BBO_stream':True,
    'REST_helper_mutation_scope':'only captured row whose symbol equals BTC.symbol; six external DATA fields; every other captured row retained',
    'receipt_restamp_or_product_clock_change':False,'runtime':False})

forward=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+REL,tofile='b/'+REL))
inverse=''.join(difflib.unified_diff(new.splitlines(keepends=True),old.splitlines(keepends=True),fromfile='a/'+REL,tofile='b/'+REL))
(OUT/'CONTRACT_PRICE_PEER.patch').write_text(forward,encoding='utf-8',newline='')
(OUT/'CONTRACT_PRICE_PEER.inverse.patch').write_text(inverse,encoding='utf-8',newline='')
replay=OUT/'inverse-proof';target=replay/REL
if target.exists():
    assert target.read_bytes()==before
else:
    target.parent.mkdir(parents=True,exist_ok=False);target.write_bytes(before)
for patch_name,expected in (('CONTRACT_PRICE_PEER.patch',after),('CONTRACT_PRICE_PEER.inverse.patch',before)):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/patch_name)]
    for check_only in (True,False):
        done=subprocess.run([*command[:2],'--check',*command[2:]] if check_only else command,cwd=ROOT,capture_output=True)
        assert done.returncode==0,done.stderr
    assert target.read_bytes()==expected

data_rel='tests/unit/binance_market/rest_data/book_tickers_fapi.json'
data=subprocess.check_output(['git','show',f'{BASE}:{data_rel}'],cwd=ROOT)
assert (ROOT/data_rel).read_bytes()==data
captured=json.loads(data)
btc=next(row for row in captured if row['symbol']=='BTCUSDT')
write('NUMERIC-CAUSE-PROOF.json',{'captured_data_path':data_rel,'captured_sha256':sha(data),'captured_rows':len(captured),
    'actual_captured_BTC_fields':{k:btc[k] for k in ('symbol','lastUpdateId','bidPrice','askPrice','bidQty','askQty','time')},
    'existing_synthetic_market':{'BOOK_BASE':10000,'stream_u':'BOOK_BASE +actual emitted stream/depth counter','depth_top':['82784.30','6.401','82784.40','5.654']},
    'contradiction':'captured REST BTC head11781065283009/prices82779.90/82780.00 differs from this fixture synthetic depth/stream10000+ and82784.30/82784.40. Original peer omits watched btcusdt@bookTicker.',
    'real_source_behavior':'Reconciler seeds a missing top and can reseed a REST-ahead row after grace; Store rejects each <=held update_id without renewing receipt. Therefore that captured REST head cannot be caught by a finite run of small fixture counters.',
    'measured_runtime':'816 actual original-public-receipt freshness loop times out; no future guard reached. Exact reseed branch/stamp values not logged and NOT claimed as native observations.',
    'observer_overflow':'UNKNOWN; never used as receipt/sequence/load evidence',
    'repair':'only external peer REST BTC row matches existing synthetic depth/BBO; watched BBO name emitted through original peer current clock, aligned to actual emitted depth counter; actual decoder, ingress, native receive Clock and monotonic-id protection untouched',
    'no_candidate_runtime':'UNRUN; Root official original test decides actual causal repair'})

contract_paths={
 'tests/unit/ctl/test_market_loopback_hub.py':['serve_rest','synthetic_frame','synthetic_frames','serve_peer'],
 'src/trader/marketdata/reconcile.py':['Reconciler._take_row','Reconciler._judge','Reconciler._reseed'],
 'src/trader/marketdata/state.py':['MarketStateStore.apply_book_top'],
 'src/trader/marketdata/subscriptions.py':['SubscriptionManager._add_symbol'],
 'src/trader/adapters/paper/market.py':['PaperMarket.observation','PaperMarket.capture_clock'],
}
def named(body,prefix=''):
    for node in body:
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            name=prefix+node.name;yield name,node
            if isinstance(node,ast.ClassDef):yield from named(node.body,name+'.')
inventory={}
for relative,names in contract_paths.items():
    raw=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT);assert (ROOT/relative).read_bytes()==raw
    text=raw.decode();selected={name:{'line':node.lineno,'end_line':node.end_lineno,'sha256':sha(segment(text,node).encode()),'source':segment(text,node)} for name,node in named(ast.parse(text).body) if name in names}
    assert len(selected)==len(names),(relative,set(names)-set(selected))
    inventory[relative]={'base_sha256':sha(raw),'current_source_held':True,'contracts':selected}
write('READ-CONTRACTS.json',inventory)
receipt=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-B33-TWO-816641-CAUSAL-B.stdout.txt')
shutil.copyfile(receipt,OUT/'ORIGINAL-816-STDOUT.txt')
write('SCOPE-AND-EVIDENCE.json',{'baseline_code':BASE,'original_result':'816 causal1PASS1FAIL53.01s; service retirement PASS reused and not edited/retested','receipt_sha256':sha(receipt.read_bytes()),
    'single_file':REL,'source_changes':False,'new_runtime_or_phase_credit':False,
    'Root_ACK':'bounded external peer DATA correction approved after numeric/source contradiction read; actual receiver Clock/deadline/age/exact errors/stream lineage stay; no additional polling',
    'external_event_time':'scripted REST DATA time uses actual fixture clock at setup, like existing depth snapshot; never changes any already-received product timestamp',
    'all_other_captured_rows_preserved':True,'unchanged_actual_primary_test_is_the_causal_control':'actual3 receipt ages must be current at the genuine owned clock before exact future refusal; old captured REST-vs-small-stream failure therefore remains detectable',
    'remaining_gap':'actual native/x86 candidate runtime UNRUN; no observed seed/reseed row or freshness inferred from overflow'})
write('SYNC-START.json',{'one_normal_session':99370,'exit':1,'result':'LOCK_HELD','retry_override_break':False})
(OUT/'LESSON.txt').write_text('Read every external fixture producer before adding a freshness wait. A captured all-symbol REST BBO head can seed/reseed a synthetic Store far ahead of every small scripted stream id; real monotonic-id protection then refuses the fake stream without renewing its receipt, and longer polling cannot repair the incompatible sequence. Use one coherent external REST/depth/stream DATA universe and all actually subscribed stream names, with original transport receive clocks. Keep actual receipt/age/future/lineage oracles; do not restamp DTOs, loosen messages, increase waits or treat capped-observer UNKNOWN as evidence.\n',encoding='utf-8')
members=[]
for prefix in ('before','candidate','static-01'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('AUTHORING.json','DELTA-PROOF.json','NUMERIC-CAUSE-PROOF.json','READ-CONTRACTS.json','ORIGINAL-816-STDOUT.txt','SCOPE-AND-EVIDENCE.json','SYNC-START.json','LESSON.txt','CONTRACT_PRICE_PEER.patch','CONTRACT_PRICE_PEER.inverse.patch','build.py','prepare.py','freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(members)}
write('MANIFEST.json',{'base':BASE,'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'paths':[REL],'path_count':1,'scope':'CACHE_EXTERNAL_PEER_DATA_REPAIR_ONLY_NO_PRODUCT_RUNTIME','forward_inverse_applied_only_own_cache_and_original_bytes_restored':True,'members':inventory})
members.append(OUT/'MANIFEST.json');archive=OUT/'CONTRACT-PRICE-PEER.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members:assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'manifest_sha256':sha((OUT/'MANIFEST.json').read_bytes()),'candidate_sha256':sha(after),'patch_sha256':sha((OUT/'CONTRACT_PRICE_PEER.patch').read_bytes()),'inverse_sha256':sha((OUT/'CONTRACT_PRICE_PEER.inverse.patch').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'archive_members':len(members),'all_CRC_member_bytes_verified':True,'AST_Ruff_format_strict_Mypy':{'files':1,'exit':0},'tracked_source_unchanged':True,'runtime':'UNRUN','service_PASS_untouched':True,'no_extra_polling_waits_or_product_receipt_restamp':True}
write('DELIVERY.json',delivery);print(json.dumps(delivery))
