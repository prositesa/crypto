from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
base = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
P = base / 'native-contract-price-v1/handler-invalidation-remedy-v1/book-diagnostic-v1'
label = 'ROOT-PRICE-DIAG-FFE-ARM'
rp = R / f'.cache/integration/receipts/{label}.json'
r = json.loads(rp.read_text(encoding='utf-8'))
assert r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(r['worktree']) / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
data = raw.read_bytes()
(R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
lines=data.decode('utf-8').splitlines()
book=next(json.loads(x.split(' ',1)[1]) for x in lines if x.startswith('NATIVE_BOOK_WAIT_DIAG '))
transport=next(json.loads(x.split(' ',1)[1]) for x in lines if x.startswith('NATIVE_PRICE_TRANSPORT_DIAG '))
assert book['actual_rest_depth_requests']==0 and book['counters']['depth_events']>0
assert book['snapshot_faults']=={'TIMEOUT':3}
assert all(row['original_transport_protocol']=={'module':'anyio._backends._asyncio','class':'StreamProtocol'} for row in transport['unclosed_rows'])
(P/'ROOT_ACTUAL_FFE_RESULT.json').write_text(json.dumps({'grade':'ACTUAL_NATIVE_RED_CALL_TEARDOWN_CLEAN_SOURCE','source':r['before']['head'],'book_metadata':book,'transport_metadata':transport,'raw_sha256':hashlib.sha256(data).hexdigest(),'measured':'115native depth events buffered, zero HTTP depth requests reached fakehost; 4snapshotrequests/3TIMEOUT, no loaded snapshot. Actual unclosed transport protocol AnyIO StreamProtocol. Precise transport phase/cancellation cause still unproven; no WS leak attribution.'},indent=2)+'\n',encoding='utf-8')

Q = base/'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1/writer-scope-v1'
assert Q.is_dir() and Q.resolve().is_relative_to(R.resolve())
Q = Path('\\\\?\\'+str(Q))
pg=json.loads((Q/'pg-api/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity_exact']
W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
head='2554c05a8f8b6792c00becc5345443ae2fa62927'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
old=subprocess.check_output(['git','show','fc111c2fe864a2d19989f4c2efe9f9adf06bf233:src/trader/risk/durable_state.py'],cwd=W).decode('utf-8')
current=(W/'src/trader/risk/durable_state.py').read_text(encoding='utf-8')
t=ast.parse(current)
kind=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='FinancialHead')
method=next(n for n in kind.body if isinstance(n,ast.FunctionDef) and n.name=='prepare')
assert len(method.body)==1 and isinstance(method.body[0],ast.With)
method.body=method.body[0].body
assert ast.dump(t,include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
(Q/'ROOT_SOURCE_REVIEW.json').write_text(json.dumps({'grade':'BOUNDED_SOURCE_REVIEW_CLOSED_NO_OPEN_FINDINGS_NATIVE13_UNRUN','head':head,'whole_product_AST_inverse_exact_only_prepare_with':True,'original_parent_guard_reducer_SQL_cash_reservations_scope_helper_held':True,'new_observer_API_defect_335_preserved_and_fixed255':True,'fixed_global_UNWIND_identity_filter_before_other_thread_state':True,'actual_HOST_API_3_14_smoke_reviewed':True,'limits':'no perf/N1/wholephase/integrated_final_review acceptance'},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; b=p.read_bytes(); s=b.decode('utf-8')
old_line=next(x for x in s.splitlines() if 'STARTONLY ROOT-PRICE-DIAG-FFE-ARM' in x)
utc=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-PRICE-DIAG-FFE-ARM actualRED call+teardown/CLEAN, canonicalraw/ROOT_ACTUAL_FFE_RESULTsaved. Measured115native depth events/BUFFERING, actualfakehostHTTPdepthrequests0, 4snapshotcalls/3TIMEOUT/no loaded snapshot. Unclosed originaltransportprotocol ANYIO StreamProtocol (notWS attribution); precisefailurephase/cancelcause stillUNPROVEN. RoottracesoriginalHTTP path, no deadline/transportselectionwaiver. STARTONLY ROOT-WRITER13-255-ARM all13 currentaffectedcontrols on clean2554c05a8f8b6792c00becc5345443ae2fa62927/currentPGGREEN/fullidentityexact. ONEoriginal FinancialHead.prepare syncwith SourceindependentRootwholeASTinverse reviewCLOSED0; fixednewmonitorAPI globalUNWIND/codefilter actualHOSTsmokeGREEN; prior335preparation defect preserved/notnativepass. Old9 genuinelyaffected +new4, originaldirect2/math/SQL/scoperetirement unchanged. CurrentN1cProfilestilldiagnostic; after13terminal disableONLYactiveprofilecontext thenfreshPG/unprofiledN1+failedCLK/unrunH1; no duplicatepassedH1. SYSTEME11+UIDactualworker/CREATEDreopen andSI9Claude actualcontrols writing; default/finaltrain/full5/6/deployOPEN.'
s=s.replace(old_line,entry,1); assert p.read_bytes()==b
p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Preserve measured HTTP snapshot failure and start qualified Writer controls'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
