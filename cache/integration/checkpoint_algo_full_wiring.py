from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1'
BASE = 'b95e8b3a6a93725f9f56a744ca4f0c3fc4fea7c7'
FILES = ['src/trader/execution/protection.py','src/trader/store/repos/recon_runtime.py','src/trader/sys/service/recon_runtime.py','tests/unit/service/test_native_recon_algo_receiver.py']
def original(name):
    return subprocess.check_output(['git','show',BASE+':'+name],cwd=W).decode('utf-8')
def methods(source):
    parsed = ast.parse(source)
    result = {}
    for node in parsed.body:
        if isinstance(node,ast.ClassDef):
            for item in node.body:
                if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    result[node.name+'.'+item.name] = ast.dump(item,include_attributes=False)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            result[node.name] = ast.dump(node,include_attributes=False)
    return result
changed, added = {}, {}
for name in FILES[:3]:
    before,after=methods(original(name)),methods((W/name).read_text(encoding='utf-8'))
    assert before.keys() <= after.keys()
    changed[name]=sorted(key for key in before if before[key]!=after[key])
    added[name]=sorted(after.keys()-before.keys())
assert changed[FILES[0]] == []
assert changed[FILES[1]] == ['NativeReconRepository._local_census_owned']
assert 'NativeReconRepository._publication_marker_pending' not in changed[FILES[1]]
assert 'NativeReconRepository._protection_checkpoint_owned' not in changed[FILES[1]]
assert 'NativeLocalStateSource._commit_full_owned' not in changed[FILES[2]]
assert 'NativeLocalStateSource._validate_full_pass' not in changed[FILES[2]]
assert 'NativeLocalStateSource._verify_full_owner' not in changed[FILES[2]]
before_test,after_test=methods(original(FILES[3])),methods((W/FILES[3]).read_text(encoding='utf-8'))
new_tests=sorted(set(after_test)-set(before_test))
assert new_tests == ['test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion']
assert len(ast.parse((W/FILES[3]).read_text(encoding='utf-8')).body)>0
checker=R/'_wf/codex-01a187fc/check_async_fixture_loops.py'
command=['C:/Python314/python.exe','-I','-B','-X','utf8',str(checker),str(W),FILES[3]]
before=subprocess.run(command+['--revision',BASE],capture_output=True,encoding='utf-8')
assert before.returncode==1 and 'async _case' in before.stdout
after=subprocess.run(command,capture_output=True,encoding='utf-8')
assert after.returncode==0
(Q/'ASYNC_FIXTURE_BEFORE.log').write_text(before.stdout+before.stderr,encoding='utf-8')
(Q/'ASYNC_FIXTURE_AFTER.log').write_text(after.stdout+after.stderr,encoding='utf-8')
env=dict(os.environ)
env['PYTHONPATH']=str(W/'src')
checks=[
 [str(R/'.venv/Scripts/ruff.exe'),'check',*FILES],
 [str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES],
 [str(R/'.venv/Scripts/mypy.exe'),'--strict',*FILES],
 [str(R/'.venv/Scripts/lint-imports.exe'),'--no-cache'],
]
checked=[]
for i,command in enumerate(checks):
    run=subprocess.run(command,cwd=W,env=env,capture_output=True,encoding='utf-8')
    log='FULL_WIRING_STATIC_'+str(i)+'.log'
    (Q/log).write_text(run.stdout+run.stderr,encoding='utf-8')
    checked.append({'command':command,'exit':run.returncode,'log':log})
    if run.returncode:
        raise RuntimeError(run.stdout+run.stderr)
rule='(41) Before calling a fixture from an async test/helper, trace its real helper calls for asyncio.run. Create such a fixture synchronously before entering the running loop and pass its actual objects into the coroutine; never nest asyncio.run, replace the real owner with a mock, or count a setup error as a product failure. Run the cheap async-fixture AST check against the actual task source before native execution.'
assert (W/'AGENTS.md').read_text(encoding='utf-8').count(rule)==1
p=W/'docs/HANDOFF.md'
old=p.read_bytes()
lines=old.decode('utf-8').splitlines()
ii=[i for i,line in enumerate(lines) if line.startswith('SOURCE_WIP / NATIVE_UNRUN. Owner recon_takeover successor')]
assert len(ii)==1
claim=('SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor / Root01a187fc / win-naji, SAME branch/task134. Actual Source/Store/FULL ALGO wiring now authored after approved claim74d and explicit frozen PR153/UID149 protection overlap releases. Original compare sidecar before/after/evidence/effects tuple is retained in captured pass; actual independent Source completion Task acquires original sorted scope/trade Cover locks, invokes original RetainedJob -> original Writer.call -> one FULL. Same FULL writes complete native cover successor and closed execution.native.algo.pending +original authenticated outbox, original5field full_pass marker EXACT, original financial/machine/checkpoint publication retained. Source-issued receipt after actual transaction exit/financial finalization gates original-loop install of exact expected after images; original task alone retires locks after physical callback/installation; observer timeout/cancel never unlocks or revokes real COMMIT. Cleanup drains original _collect independently and joins completionTask before pool disposal, no per-pass quiesce or shared RetainedJob edit. Strict pending replay authenticates audit owner/cover adjacency/unique outbox/next actual matching full marker/pass hash/financial roots; census includes debt, account projection refuses unresolved effects. New5 native SQL/Source-owned worker controls authored for real uncommitted Writer/cancelled observer/rollback/missing or wrong marker/stale cover; declared image/fixture marker DATA NEVER mint a full Source pass or healthy/default factory. Original6 lock DATA tests remainUNRUN and their setup is corrected BEFORE native: actual b95 AST async _case->filled_rig->asyncio.run RED1, current synchronous fixture before loop GREEN0; exact cause logs ASYNC_FIXTURE_BEFORE/AFTER.log in algo-prepared-receiver-v1, cheap own _wf/codex-01a187fc/check_async_fixture_loops.py published after sharedinfra notice. Exact Root-reserved Rule41 is in AGENTS same correction commit; Root will mirror main/Claude checker. Whole4 Ruff/check/format/strictmypy GREEN,32 task-source import contracts GREEN; Source _commit_full_owned/_validate_full_pass/_verify_full_owner AST exact, Store publication marker/protection checkpoint exact, all prior Desk methods exact plus additive retirement. Initial lint/mypy fixture API/type findings retained before native. ALGO total11UNRUN (6DATA+5nativeSQL/collector); actual whole Source authorization/end-to-end/hardware/gates remainUNRUN. QUERYd860 reviewOPEN1 with earlier Source discarded-pass reception/current OMS receipt bug, original-source causal control6ebe/all11UNRUN; NO product timing fix before real permitted cause evidence. Absence69c6UNRUN, execution.py fence unchanged/no mapper substitute. Historical mandatory PG a2d RED10 unique unowned blockers retained (account_seed positions, router helper/root_policy/account_homes/supervisor pins, brain_specs/test_specs deciders pins); Root/E11 own current-parent remedies. No native dispatch/READY/merge/phase5+6 closure. ClaudeF full50318+1skip perleg GREEN/released to Root, source still0 until exactclean PG and affected-leg release. Actual remaining producer gaps sent Root: SYSTEM_STARTUP_RECOVERY_DELTA_PROPOSAL.json, original actor.resume_system must run/retain reports before first _submitted/write/Source.start; actual empty reports legitimate, absent issuer unknown. Restore supplement approved by Root, exact claim must precede next edits: actual retained native census validates complete canonical Cover+original Risk/entry/fill/association/boot/deadline, same-boot only, sorted real scoped Desk locks/no I/O install under issued original census/owner/Task; foreign historical mono remainsUNKNOWN, never restamp. Current _read_local_state never merges actual covers into new trade/algo projection and _first_cover_owned refuses existing native images, so restore/first-cover consumer must supply this genuine projection before filled-history validation. Original SYSTEM recovery uses RESTART_UNRESOLVED forSENT/UNKNOWN or RESTART_NO_TX2 forNOT_SENT, no TX2_COMMITTED(now). External effect dispatch/recovery, exact opaque child via existing bounded Binance.order_by_id, retired cover support, complete native whole Source/PAPER/default/fullRuntime/acceptance remain OPEN. Next exact restore claim then actual retained census/install/projection consumption; Root/E11 startup producer outside current runtime_inputs lease; no source stop at foundation. Normal sync prior86685/42795/68826/99703 LOCK_HELD, latest60771 previously pending, no force or cache-mirror claim. الربط الفعلي مكتوب وفحوصه الساكنة ناجحة؛ التشغيل والقبول الكامل ينتظران المنتج الحقيقي للاستئناف والفحوص المؤهلة.')
lines[ii[0]]=claim
rr=[i for i,line in enumerate(lines) if line.startswith('| E13/E17 native reconciliation runtime |')]
assert len(rr)==1
lines[rr[0]]='| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | SOURCE_WIP/native0: actual ALGO same-FULL/retained physical task/true receipt/loop install wired,11UNRUN; genuine startup SYSTEM provenance and complete-cover restore/projection consumer stillOPEN. Rule41 correction measured BEFORE/AFTER AST1->0, no product/native pass inferred. Prior PGRED10/current-parent owner remedies, query11+absence6 causalUNRUN/product fixesHOLD. Next Root-approved restore exact claim/census/current-loop install and original recovery, actual opaque child, authoritative qualified native only afterRoot release. |'
assert p.read_bytes()==old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--',*FILES,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','feat(recon): wire actual full algo custody and fix measured nested-loop fixture setup']]:
    subprocess.run(command,cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
proof={'status':'SOURCE_FULL_WIRING_WIP/NATIVE11UNRUN/EXTERNAL_RECOVERY_HELD','head':head,'base':BASE,'owner':'/root/recon_takeover','files':{name:hashlib.sha256((W/name).read_bytes()).hexdigest() for name in FILES},'changed_original_methods':changed,'added_methods':added,'old_core_actual_commit_validate_owner_unchanged':True,'original_fullmarker5fields_exact':True,'whole_source_receipt':'Actual original _publish_full_owned issues after Writer transaction exit; _commit_full_owned finalizes real financial frame; native Source completion Task installs exact expected Cover after images and retires original locks independently of observer','pending':'Closed execution.native.algo.pending, actual audit owner/cover seq adjacency/unique outbox/subsequent matching actual original marker/pass/financial roots; native census replay refuses dangling or changed lineage, no row-as-authority','tests':'6 corrected original lock DATA nodes +5 new native actual SQL/Source-owned collector nodes; no healthy full Source factory/pass proof or LIVE/ARM native result claimed','all_native':'UNRUN/no dispatch','checks':checked,'fixture_fix_measured':{'before':{'source':BASE,'exit':before.returncode,'log':'ASYNC_FIXTURE_BEFORE.log'},'after':{'exit':after.returncode,'log':'ASYNC_FIXTURE_AFTER.log'},'cause':'Original async _case called synchronous filled_rig containing asyncio.run; fixed actual synchronous setup before loop, same real objects passed; no mocks','rule41':rule,'checker':str(checker),'checker_sha256':hashlib.sha256(checker.read_bytes()).hexdigest(),'product_failure_claim':False},'initial_static_findings':['New lifecycle C901/statement-count and cleanup TRY301 annotations narrowed to actual full custody/retirement; no old algorithm move/refactor','New SQL fixture AlgoRequest is Pydantic, not dataclass: original strict model_validate used; actual optional entry CID explicitly type-checked before binding; fill size derives from original native quantity','Initial simple stdlib nested-loop diagnostic reproduced exact RuntimeError and unawaited-coroutine warning; no product/native imports, native result not inferred'],'remaining':['genuine startup original SYSTEM report producer routed Root/E11, runtime_inputs.py untouched','approved complete native Cover/census restore and genuine local trade/algo projection consumer, original same boot/deadline only','original SYSTEM report consumption without sent-time renewal; external effects held until genuine provenance','actual opaque child producer/original AlgoEngineEvidence handling/retired support','queryOPEN1 and absence original-source causal tests before product fixes','mandatory exactclean pregate/current-parent owner remedies +printed all-owner affected receipts, integrated review/native/ARM/verified merge/release/phaseOPEN']}
(Q/'FULL_WIRING_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'changed_original_methods':changed,'native_unrun':11},indent=2))
