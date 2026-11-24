"""Release complete existing public producer/wire inputs, never a private server copy."""
from pathlib import Path
import ast,difflib,hashlib,json,subprocess,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');H='694ad997ee30fc40e0db3ea431f1b48c8d6b1c07';B='6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b'
R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert not O.exists() and git('rev-parse','HEAD').decode().strip()==H and not git('status','--porcelain')
assert git('rev-parse','refs/remotes/origin/codex/p6-phase-join-01a20b61').decode().strip()==H
initial=C/'.cache/integration/p6-trade-market-01a20b61/delivery-v2/manifest.json';initial_raw=initial.read_bytes();assert sha(initial_raw)=='943ff761685c3752c7eae725c997c5e19c528095a9624d3fe20fa5232df9cabb'
old=json.loads(initial_raw);producer={r['path'] for r in old['files'] if r['path'].startswith('src/')};assert len(producer)==15
repair=json.loads((C/'.cache/integration/p6-trade-market-01a20b61/ven-repair-review-packet-head.json').read_bytes())
wire={'src/trader_domain/health_wire.py','src/trader_domain/trade_page_budget.py'}
tests={r['path'] for r in old['files'] if r['path'].startswith('tests/')}|{p for p in repair['changed_paths'] if p.startswith('tests/')}|{'tests/unit/binance_market/test_market_client.py','tests/unit/binance_read/test_scope_law.py','tests/hardening/h3/test_write_paths.py','tests/unit/service/test_trade_wire.py','tests/unit/service/test_trade_wire_page_capacity.py','tests/unit/domain/market_support.py','tests/unit/domain/candle_support.py','tests/unit/marketdata/hubrig.py','tests/unit/marketdata/support.py','tests/unit/service/trade_core_native_controls.py'}
paths=sorted(producer|wire|tests)
assert all(p.startswith(('src/trader/adapters/binance/','src/trader/marketdata/','src/trader_domain/','tests/')) for p in paths)
assert not any(p.startswith(('deploy/','scripts/','src/trader_safebox/','src/trader_dash/','src/trader/sys/service/','tests/unit/brain/')) for p in paths)
O.mkdir(parents=True);pins={};archive_files={};patches=[]
for path in paths:
    raw=git('show',H+':'+path);blob=git('rev-parse',H+':'+path).decode().strip()
    before_run=subprocess.run(['git','-C',str(R),'show',B+':'+path],capture_output=True)
    before=before_run.stdout if before_run.returncode==0 else b''
    if before_run.returncode not in (0,128):raise RuntimeError('Unexpected base object refusal')
    afterpath=O/'source'/path;afterpath.parent.mkdir(parents=True,exist_ok=True);afterpath.write_bytes(raw)
    archive_files['source/'+path]=raw
    if before_run.returncode==0:archive_files['base6b/'+path]=before
    if path in producer|wire:
        patches.append(''.join(difflib.unified_diff(before.decode().splitlines(True),raw.decode().splitlines(True),fromfile=('a/'+path if before_run.returncode==0 else '/dev/null'),tofile='b/'+path)))
    pins[path]={'git_blob':blob,'sha256':sha(raw),'bytes':len(raw),'base6b_sha256':sha(before) if before_run.returncode==0 else None,'scope':'public_producer' if path in producer else 'public_wire_or_page_budget' if path in wire else 'fixture_or_public_control_input','adoption':'H3 reference/schema-fixture only; active scanner ownerP5' if path=='tests/hardening/h3/test_write_paths.py' else 'Contextual current P5 adoption; never overwrite newer publicPR215 or financial/private source'}
patch=''.join(patches).encode();(O/'PUBLIC17-vs6b.patch').write_bytes(patch);archive_files['PUBLIC17-vs6b.patch']=patch
r3=C/'.cache/integration/p6-core-trade-adapter-01a20b61/r3/server.patch';r3raw=r3.read_bytes();assert sha(r3raw)=='9033bc1b69ccfc5beffec7d5df6c4ce6dee98d9bce8d75e39d00489f6f7f2194'
added='\n'.join(s[1:] for s in r3raw.decode().splitlines() if s.startswith('+') and not s.startswith('+++'))
assert not any(word in added for word in ('brain_current_status','CurrentStatusOwner','installation_retired','AccountStatusReportV2','notify_startup'))
archive_files['SERVER_PUBLIC_R3_ONLY.patch']=r3raw;(O/'SERVER_PUBLIC_R3_ONLY.patch').write_bytes(r3raw)
raw=git('show',H+':tests/unit/service/test_server.py');tree=ast.parse(raw);lines=raw.decode().splitlines(keepends=True);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='FakePublicHub')
methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {'trade_universe','trade_detail','borrow_trade_detail'}];assert len(methods)==3
snippet='from trader_domain import trade_display as td\n\n# Add only these methods inside the existing P5 FakePublicHub; preserve its private tests/imports.\n'+''.join(''.join(lines[n.lineno-1:n.end_lineno])+'\n\n' for n in methods)
assert not any(word in snippet for word in ('brain_current_status','CurrentStatusOwner','installation_retired','AccountStatusReportV2','notify_startup'))
archive_files['FakePublicHub-PUBLIC-ONLY-methods.py.txt']=snippet.encode();(O/'FakePublicHub-PUBLIC-ONLY-methods.py.txt').write_text(snippet,encoding='utf-8')
evidence={}
for name,relative in {
'producer15_review':'.cache/integration/p6-trade-market-01a20b61/independent-review-source15.json',
'producer_semantic_repair_review':'.cache/integration/p6-trade-market-01a20b61/ven-repair-independent-review.json',
'r3_contextual_review':'.cache/integration/p6-core-trade-adapter-01a20b61/actual-cohort-adoption-v2-current/independent-review.json',
'fixture3_delivery':'.cache/integration/p6-fixture3-reconciliation-01a20b61/SOURCE-DELIVERY.json',
'current_test_literal_pin_guard':'.cache/integration/p6-phase-join-01a20b61/broad-static-repair-v1/SOURCE-GUARD.json',
}.items():
    p=C/relative
    if not p.exists():
        if name=='fixture3_delivery':
            p=C/'.cache/integration/p6-fixture3-reconciliation-01a20b61/fixture3/SOURCE-DELIVERY.json'
        if not p.exists():raise RuntimeError('Missing named existing evidence '+name)
    data=p.read_bytes();evidence[name]={'path':str(p),'sha256':sha(data)};archive_files['evidence/'+name+'.json']=data
manifest={'format':'p6.p5.complete-existing-public-input-closure.v3','status':'EXISTING_REVIEWED_PUBLIC_SOURCE_INPUTS_RELEASED_CONTEXTUAL_ADOPTION_REQUIRED_NOT_FINAL_ACCEPTANCE','source_head':H,'public_base_comparison_only':B,'public_source_files':17,'fixture_input_files':len(tests),'files':pins,'existing_maps_reused':['producer15 manifest943ff','semantic repair667/05293','R3 public patch9033/review6ff1','fixture3 f3b/425','current source guard9 5b771'],'evidence':evidence,'server_contract':'Do NOT copy whole590/e920 server. Preserve/restore currentP5 original950 private imports/constructor/Brain suffix; SERVER_PUBLIC_R3_ONLY.patch contains only approved public additions, no denied private STATUS addition. Metadata19 stays separately owned in P5. No privateSTATUSmodule delivered.','FakePublicHub_contract':'Only three missing public protocol methods plus td import are supplied as separate AST-source snippets. They intentionally refuse unexpected Trade calls in legacy fixtures; preserve original private tests.','adoption_contract':['Read currentP5 API/deltas; contextually apply public source hunks against currentPR215/P5, never stale whole-copy over newer source. Base6b is a comparison aid, not a reset target.','Public17 includes HubParts.display_rest, MarketHub real public Trade methods, Domain Trade DTO/health_wire frames and actual page fitter.','Existing direct/public tests are immutable implementation inputs; keep currentP5 financial/funding/scope/global guards and privateBrain. H3 scanner is currently P5-owned; retain currentSchema ReadResult13 fixture and112 old assertions.','Current source-only review/953PASS5FAIL and fixture467PASS1FAIL are bounded historical evidence; finalcurrent context must receive actual integrated review/full officialPG/all affectedimporters/Linux andnative asrequired. No unchangedGREEN replay or legacyRED promotion.'],'original_P5_first_failure':'Actual30b PG95errors9files/complete report preserved: missing publicClosure+unreleased privateSTATUS import. This packet supplies the missing public inputs and explicitly excludes that private import.','not_delivered':['entire server.py','brain_current_status or any privateBrain module','Source17/SafeBox/Kernel/Gate/IMAGE/watch','financial/legacyConfigCycle source','runtime/native/phase/release/deploy approval'],'runtime_or_source_worktree_mutated':False}
m=(json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode();(O/'MANIFEST.json').write_bytes(m);archive_files['MANIFEST.json']=m
with zipfile.ZipFile(O/'PUBLIC-CLOSURE.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(archive_files.items()):z.writestr(name,data)
with zipfile.ZipFile(O/'PUBLIC-CLOSURE.zip') as z:
    assert z.testzip() is None and set(z.namelist())==set(archive_files) and all(z.read(n)==b for n,b in archive_files.items())
print(json.dumps({'source':H,'public_files':17,'fixture_inputs':len(tests),'manifest_sha256':sha(m),'archive_sha256':sha((O/'PUBLIC-CLOSURE.zip').read_bytes()),'byte_CRC_members':len(archive_files)}))
