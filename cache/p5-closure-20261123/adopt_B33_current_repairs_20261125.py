from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'; D=A/'B33-current-repairs-20261125/core'
BASE='8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('B33_adopt_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('B33_adopt_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
raw=(D/'MANIFEST.json').read_bytes(); assert hashlib.sha256(raw).hexdigest()=='1fba25c418a27e59c18b88b8bebf601fa7cce2fa021fc0fc7aae01e0d0d335dd'
m=json.loads(raw); pending={}
for name in m['paths']:
    old=(D/'before'/name).read_bytes(); new=(D/'candidate'/name).read_bytes()
    assert (R/name).read_bytes()==old
    assert hashlib.sha256(new).hexdigest()==m['members']['candidate/'+name]['sha256']
    ast.parse(new); pending[name]=new
assert len(pending)==6 and all(n.startswith('tests/') for n in pending)
for name,new in pending.items(): (R/name).write_bytes(new)
status='Root adopts B33 six-test repair packet1fba25c4: deterministic actual146/430 cost pins (+one generator per row; type/copy/hash counts held), all five canceled private CODE/DATA-forgery subjects removed including two priorPASS, actual raw-price stream lineage/unchanged receipt preserved, exact loader name/order corrected, and readonly replay census captured after proving the single required startup-grade audit/valid old chain and unchanged full outbox/order/fill. Full exact post-replay census and all financial/root/machine/refusal assertions stay; current runtime not yet GREEN. Native-listing8b causalFAILED5 ended0PASS5FAIL/66.22s/archivef7fc8909: old3missing-input codes gone, first actual refusal now SIZE_BELOW_MINIMUM; Default author measures actual fixture request/filter/budget arithmetic, no cap/gate relax. Guard-cost752 terminalRED163.40/archiveb1e81deb; cProfile/thread timer statistics INVALID (monitoring slot conflict and impossible totals), no hotspot/product-saving credit. Its two numeric kernel load/memory samples remain actual metadata only. Core replaces observer with finite proper3.14 monitoring and a small Linux lifecycle control before another native measure. Original5s/6s unchanged. Source1+test6 integrated review debt and changed controls remain; combine fixes before whole final train. All18 phase exits/hardening/mutations/verifiedmerge/release/officialdeploy OPEN.'
def replace(path,prefix,value):
    old=path.read_text(encoding='utf-8');rows=old.splitlines(keepends=True);i,=[i for i,row in enumerate(rows) if row.startswith(prefix)];rows[i]=value+'\n';assert path.read_text(encoding='utf-8')==old;path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | Native listing source1+B33 test6 integrated; changed controls/review pending. Five positives now expose real SIZE_BELOW_MINIMUM; bounded fixture arithmetic repair active. Native finite observer repair active after invalid cProfile experiment. Combine before final whole train; all18 full exits OPEN. |')
replace(R/'docs/HANDOFF.md','| P5-B55-STATIC-CACHE-20261125 |','| P5-B55-STATIC-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Actual B33 successor test6/manifest1fba25c4 adopted contextually on8b. Original6402PASS8FAIL immutable; real SQL-grade boundary/full readonly census retained, only canceled private-forgery subjects retire. Current changed runtime/review pending. |')
replace(R/'docs/HANDOFF.md','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root; p5_default_contract_repairs CACHE / Codex01a20925 / win-naji | Actual listing fix removed3inputrefusals; failed5 still RED66.22/f7fc8909 with SIZE_BELOW_MINIMUM first. Sole CACHE default execution/fullpath2 lease: measure request/filter/budget and repair genuine positive setup; no product/cap/gate change without measured Root design. |')
replace(R/'docs/HANDOFF.md','| P5-FILL-PROTECTION-20261124 |','| P5-FILL-PROTECTION-20261124 | Root; p5_waveb_core finite observer CACHE / Codex01a20925 / win-naji | Native cost752 terminalRED/b1e81deb; cProfile statistics INVALID/UNKNOWN, kernel2samples validmetadata only. Replace with finite local monitoring events/per-thread segments +one Linux lifecycle control, no cProfile/TPE/Future changes. Original5s/6s/source/subjects held; Root official run pending. |')
p=R/'docs/spec/mistakes-ledger.md';old=p.read_text(encoding='utf-8');marker='### P5-B33-REAL-STARTUP-BOUNDARY-AND-OBSERVER-API-20261125';assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nActual B33 6402PASS8FAIL separates outdated cost/contract/private-forgery assumptions from real SQL effects. Preserve actual stream metadata on identical scalar+Decimal text, exact factory ordering, all real foreign/clock/durable checks and full physical census. A reopened Writer intentionally commits SQLITE_STARTUP_GRADE; verify its exact action/context/old-chain link and typed payload before capturing the readonly-load baseline, then require the entire census unchanged afterward. Never bless arbitrary audit increments. The event count pins rise exactly one generator start per completed instrument; other type/copy/hash counts remain. Separately native752 profiler incorrectly used sys.getprofile as cProfile ownership and thread_time_ns with3.14 monitoring callbacks, causing slot conflicts/impossible cumulative times. Archive it INVALID, not a hotspot or performance result. Proper finite local monitoring/per-thread segments must first pass a deterministic Linux lifecycle/concurrency control before another costly native run; no deadlines or product protections change.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'test: align current market and recovery oracles with actual contracts',[*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD');assert not g.git(R,'diff','--name-only',BASE,head,'--','src','scripts')
proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':name,'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in pending.items()],'manifest':str(D/'MANIFEST.json'),'manifest_sha256':hashlib.sha256((D/'MANIFEST.json').read_bytes()).hexdigest(),'product_unchanged':True,'runtime':False,'phase_acceptance':False}
(D.parent/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=A/'current-v7.json';v=json.loads(p.read_text());assert v['p5_current_root_code_head']==BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_B33_current_test_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Full static PG; cheap changed remaining B33 controls and fixture minimum repair, same integrated source1/test6 review; combine before whole final train.')
v['p5_current_source_review'].update(current_head=head,status='OPEN_NATIVE_LISTING1_AND_B33_TEST6_INTEGRATED_DELTA')
v['p5_current_diagnostics'].update(all_terminal=True)
v['p5_current_diagnostics']['current_guard_cost'].update(state='TERMINAL_RED_INVALID_PROFILE_STATISTICS',archive_sha256='b1e81debf38fb93c6d0b235f346a8b415b8b4b4d13a1926b8ef52e5489360890',pytest_seconds=163.40,owned_cleanup=True,kernel_samples=2,profile_cost='INVALID_NO_HOTSPOT_OR_PERFORMANCE_CREDIT')
v['p5_current_diagnostics']['native_listing_failed5']={'head':BASE,'state':'TERMINAL_RED_DIAGNOSTIC','passed':0,'failed':5,'pytest_seconds':66.22,'archive_sha256':'f7fc8909e007f15436ea08681ee9e65c35cb82e10b787ef2691bea8de556fbc0','owned_cleanup':True,'next_reason':'SIZE_BELOW_MINIMUM'}
v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING');p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge'])
v=json.loads(p.read_text());v['p5_carrier_pr']['push_state']='PUSHED';p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'test_paths':6,'product_unchanged':True,'phase_acceptance':False}))
