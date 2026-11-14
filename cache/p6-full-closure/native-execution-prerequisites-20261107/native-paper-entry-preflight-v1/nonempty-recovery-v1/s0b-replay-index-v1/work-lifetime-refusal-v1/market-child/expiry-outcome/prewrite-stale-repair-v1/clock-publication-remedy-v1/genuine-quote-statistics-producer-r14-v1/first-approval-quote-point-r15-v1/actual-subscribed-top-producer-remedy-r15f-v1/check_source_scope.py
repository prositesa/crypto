
from pathlib import Path
import ast,copy,hashlib,json,difflib,dis
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
D=Path('\\\\?\\'+str(C/'genuine-quote-statistics-producer-r14-v1/first-approval-quote-point-r15-v1/actual-subscribed-top-producer-remedy-r15f-v1').replace('/','\\'))
rel='tests/unit/service/test_native_paper_order_records.py'
original=(D/'ORIGINAL.py').read_bytes();candidate=(D/'candidate'/rel).read_bytes()
old=original.decode('utf-8');new=candidate.decode('utf-8');om=ast.parse(old);nm=ast.parse(new)
dump=lambda x:ast.dump(ast.Module(body=x,type_ignores=[]) if isinstance(x,list) else x,include_attributes=False)
name=lambda n:getattr(n,'name','')
oldmap={name(n):n for n in om.body if name(n)}
newmap={name(n):n for n in nm.body if name(n)}
added=sorted(set(newmap)-set(oldmap)); expected=['_DeclaredNativeBook','_DeclaredNativePeer','_declared_native_book','_declared_native_bulk_route','_declared_peer_quiet'];assert added==sorted(expected)
changed=[k for k,v in oldmap.items() if dump(v)!=dump(newmap[k])];assert changed==['_declared_native_streams'],changed
def segment(text,node):
 ls=text.splitlines(keepends=True);a=min([node.lineno,*[x.lineno for x in getattr(node,'decorator_list',[])]]);return ''.join(ls[a-1:node.end_lineno])
oldfun=oldmap['_declared_native_streams'];newfun=newmap['_declared_native_streams']
newblock=new[new.index('@dataclass(slots=True)\nclass _DeclaredNativeBook:'):new.index('\n\n',new.index('        assert controlled_peer.synthetic_frames is original_frames',newfun.lineno and new.index('@contextmanager\ndef _declared_native_streams(')))]
assert new.count(newblock)==1
recovered=new.replace(newblock,segment(old,oldfun).rstrip('\n'))
assert recovered.encode('utf-8')==original
on={name(x):x for x in oldfun.body if name(x)};nn={name(x):x for x in newfun.body if name(x)}
assert set(on)=={'depth','frame','frames'} and set(nn)=={'depth','frame'}
# The unchanged kline declaration and unsupported delegated stream branch are literal AST.
of=on['frame'];nf=nn['frame']
assert dump(of.body[2].orelse[0].orelse)==dump(nf.body[2].orelse[0].orelse)
assert dump(of.body[0].body)==dump(nf.body[0].body)
assert dump(of.body[-1])==dump(nf.body[-1])
# Actual depth route retains every original call/key except joined lastUpdateId.
depth=copy.deepcopy(nn['depth'])
for n in ast.walk(depth):
 if isinstance(n,ast.Dict):
  for i,k in enumerate(n.keys):
   if isinstance(k,ast.Constant) and k.value=='lastUpdateId': n.values[i]=ast.parse('baseline + depth_counter[0]',mode='eval').body
assert dump(depth)==dump(on['depth'])
# Every original route ownership, yield, restoration and assertions remains.
ot=next(n for n in oldfun.body if isinstance(n,ast.Try))
nt=next(n for n in newfun.body if isinstance(n,ast.Try))
assert dump(ot.finalbody)==dump(nt.finalbody)
assert dump(ot.body[-1].body)==dump(nt.body[-1].body)
# No test IDs/parametrization/driver bodies changed or added.
oldtests={k:dump(v) for k,v in oldmap.items() if k.startswith('test_')}
newtests={k:dump(v) for k,v in newmap.items() if k.startswith('test_')}
assert oldtests==newtests
for t in ast.walk(nm):
 if isinstance(t,ast.Call) and isinstance(t.func,ast.Attribute) and t.func.attr=='parametrize' and t.args and isinstance(t.args[0],ast.Constant):
  assert 'request' not in str(t.args[0].value).replace(' ','').split(',')
newnodes=[newmap[k] for k in expected]
assert not any(isinstance(n,(ast.Await,ast.Yield,ast.YieldFrom,ast.AsyncFunctionDef)) for x in newnodes for n in ast.walk(x))
# One original per-batch monotonic read retained; no financial or deadline operations added.
oldclock=[dump(n) for n in ast.walk(on['frames']) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='monotonic_ns']
frames=next(n for n in newmap['_DeclaredNativePeer'].body if name(n)=='frames')
newclock=[dump(n) for n in ast.walk(frames) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='monotonic_ns']
assert len(oldclock)==len(newclock)==1
for x in newnodes:
 for n in ast.walk(x):
  if isinstance(n,ast.Attribute):
   assert n.attr not in {'_root','_stamp','_works','_loans','commit_async','commit','check_prewrite','finish','evaluate','approval','deadline'}
# Source facts include original mismatch and original public-canary semantics.
lease=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R15_ACTUAL_SUBSCRIBED_TOP_PRODUCER1_LEASE.json'
pins={}
for q in [lease,W/'tests/unit/service/test_native_paper_order_records.py',W/'src/trader/marketdata/ingest.py',W/'src/trader/marketdata/link.py',W/'src/trader/adapters/binance/stream_names.py',W/'src/trader/marketdata/state.py',W/'src/trader/marketdata/book_sync.py',W/'src/trader_domain/order_book.py',W/'tests/unit/ctl/test_market_loopback_hub.py',W/'tests/unit/service/test_native_paper_initial_state.py',W/'tests/unit/binance_market/rest_data/depth_btcusdt_l100.json',W/'tests/unit/binance_market/rest_data/book_tickers_fapi.json',W/'tests/unit/service/test_native_paper_primary_effect_receiver.py']:
 pins[str(q)]=hashlib.sha256(q.read_bytes()).hexdigest()
assert hashlib.sha256(lease.read_bytes()).hexdigest()=='4d68ae34cd7f84aeec1f3449d0037fad1a11551d9522e4ae9e56f545145bd080'
depth_id=json.loads((W/'tests/unit/binance_market/rest_data/depth_btcusdt_l100.json').read_bytes())['lastUpdateId']
top_id=next(x for x in json.loads((W/'tests/unit/binance_market/rest_data/book_tickers_fapi.json').read_bytes()) if x['symbol']=='BTCUSDT')['lastUpdateId']
assert top_id>depth_id
out={'scope':'SOURCE_CONTRACT_AND_WHOLE_INVERSE_NOT_EXECUTION','original_sha256':hashlib.sha256(original).hexdigest(),'candidate_sha256':hashlib.sha256(candidate).hexdigest(),'added_private_DATA_helpers':expected,'old_top_level_changed':changed,'old_top_level_count':len(oldmap),'old_other_nodes_AST_exact':len(oldmap)-1,'whole_original_RAW_inverse':True,'unchanged_old_tests':len(oldtests),'no_new_test_ID':True,'original_yield_restoration_exact':True,'original_depth_route_algorithm_except_ID_join_exact':True,'original_kline_payload_and_unsupported_stream_delegation_exact':True,'old_functional_and_financial_oracles_exact':True,'new_helpers_sync_only':True,'original_per_batch_monotonic_read_count':1,'no_source_permission_or_root_work_mutation':True,'original_captured_depth_id':depth_id,'original_captured_BTC_REST_top_id':top_id,'difference':top_id-depth_id,'new_declared_base':max(depth_id,top_id)+1,'new_shared_book_sequence':'one revision across original socket batches; socket-specific depth pu/U ranges cover intervening stable-book revisions; same revision in BTC REST/top/depth','cadence_contract':'distinct61-symbol phase positions within5s; each emitted symbol next due=actual monotonic now+5s; resume=max(previous due,resume+phase); no shortened interval; original subscribed per-symbol BTC top retained per peer loop','cadence_limit':'Declared healthy fixture model, not guaranteed venue interarrival or measured performance','all_original_other_stream_payloads':'unchanged literal frame delegation/kline and original expanded-universe MARK path','source_pins':pins,'runtime':'UNRUN','typing':'UNRUN','phase5':'OPEN'}
(D/'SOURCE_SCOPE_PROOF.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8',newline='\n')
(D/'SOURCE.patch').write_text(''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+rel,tofile='b/'+rel)),encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in out.items() if k not in ['source_pins']},indent=2))
