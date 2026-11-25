from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'paper-native-listing-a2-20261125/core'
BASE='f58ae3cadc809f6586c96d9dd856d0670b557c0f'
FILE='src/trader/sys/service/paper_service.py'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(s)
    s.loader.exec_module(o)
    return o
g=mod('native_listing_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('native_listing_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
m=(D/'manifest.json').read_bytes()
assert hashlib.sha256(m).hexdigest()=='da0e2a1bda3de55ac654948c9753a810eb4b640bcc84bf03eaf2c89f6ff2eebf'
before=(D/'paper_service.before.py').read_bytes()
new=(D/'paper_service.candidate.py').read_bytes()
assert (R/FILE).read_bytes()==before
assert hashlib.sha256(new).hexdigest()=='7ba8d3750733a08f954fa61ce43f2f9987772fef7079016e0a0f7954a87ec2dd'
(R/FILE).write_bytes(new)
status='Actual A2 onf58 ended22PASS5FAIL/222.8s/archive9535d477; B33 onc1 ended6402PASS8FAIL/1796.2s/archive4b87c073, both clean/owned cleanup. Root adopts one measured product fix: the native PAPER repository had no RISK_LISTING because only earlier public/Core source fetched exchangeInfo. Native _stage_inputs now performs the original public weight1 fetch_instrument_risk(USD_M) on its own bound source before native inputs/recovery, with current-owner checks around await. Parser, clock, budgets, unknown refusal and all original test assertions stay. This removes a source-proven missing input, not a claimed pass; exact changed five-case diagnostic follows new official fullPG. Successful prior evidence remains source-bound; no full B9 replay before the remaining fixes are assembled. Static authors disjoint six-test B33 corrections; intentional SQLITE_STARTUP_GRADE must be proven before establishing readonly replay census. Current Guard-cost diagnostic752 runs on frozen unchangedf58 product in test3, unqualified/NOT_ISOLATED. Full phase18/hardening/mutations/final exact train/review/verifiedmerge/release/deploy remain OPEN.'
def replace(path,prefix,value):
    old=path.read_text(encoding='utf-8'); rows=old.splitlines(keepends=True)
    i,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[i]=value+'\n'; assert path.read_text(encoding='utf-8')==old
    path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | Measured native risk-listing startup fix adopted; next only the five failed acceptance cases after official PG. B33 6402PASS8FAIL retained; six-test repairs authoring, native cost diagnostic running. All18 exits/finaltrain/merge/release/deploy OPEN. |')
replace(R/'docs/HANDOFF.md','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |','| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | D-P5-NATIVE-RISK-LISTING-STARTUP-20261125: exact paper_service1 fix adopted fromda0e2a1b. Original public exchangeInfo parser/source on native PAPER controller, current check after await; no fixture/oracle change. Changed five-case diagnostic pending; prior f58 A22PASS5FAIL immutable. |')
p=R/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8')
decision='- **P5 CURRENT MEASURED REPAIR DECISIONS, 2026-11-25:** D-P5-NATIVE-RISK-LISTING-STARTUP-20261125 reuses the real public exchangeInfo weight1 producer after the native PAPER source binds, before native input/S9 recovery; the previous public/Core fetch cannot populate another repository. Real close checks surround await; no listing copy, freshness renewal, permission or risk relaxation. D-P5-READONLY-CENSUS-AFTER-STARTUP-GRADE-20261125 preserves the intentional actual Store.open_paper SQLITE_STARTUP_GRADE audit and all readonly replay checks: prove only that startup action/valid original chain plus unchanged durable data, then capture full fresh physical census BEFORE load/replay and require exact equality afterward. Static six-test CACHE lease covers event_cost, binance_capabilities, contract_prices, native_paper_service, system_journal and native_store_operating only; no product edits, no dropped SQL assertions. Root owns integration/runtime; canceled own CODE/DATA forgery cases follow§1a including previously passed variants.\n'
assert decision.split(':',1)[0] not in old
anchor='- **Current P5 source:**'
p.write_text(old.replace(anchor,decision+'\n'+anchor,1),encoding='utf-8',newline='\n')
p=R/'docs/spec/mistakes-ledger.md'; old=p.read_text(encoding='utf-8')
marker='### P5-NATIVE-PAPER-NEEDS-ITS-OWN-RISK-LISTING-20261125'
assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nActual f58 A2 five positives failed after valid AI/local operating setup; first refusal was CALC_FAILURE/LIQUIDITY_UNKNOWN/INSTRUMENT_UNMAPPED. Native repository.market starts empty; public/Core exchangeInfo had been loaded into another controller. The native source must invoke its original fetch_instrument_risk public GET/strict parser/source completion once after binding, before native inputs/recovery. Preserve original budget/clock/revocation checks and all tests. Existing five genuine acceptance cases are the regression; no substituted metadata or healthy flag. Actual changed runtime is pending. Keep intentional startup-grade audit separate from readonly financial replay when measuring physical census; prove its exact action/chain, never ignore all audit changes.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'fix: load risk filters into the actual native PAPER source',[FILE,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD')
proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':FILE,'sha256':hashlib.sha256(new).hexdigest()}],'manifest':str(D/'manifest.json'),'manifest_sha256':hashlib.sha256(m).hexdigest(),'runtime':False,'phase_acceptance':False}
(D.parent/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=A/'current-v7.json'; v=json.loads(p.read_text())
assert v['p5_current_root_code_head']==BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_native_listing_startup_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Run exact five failed cases after new PG; combine six-test B33 repair before next qualifying whole train. Finish bounded native cost/load diagnostic; keep all18 exits OPEN.')
v['p5_current_source_review']={'status':'OPEN_NATIVE_LISTING1_PLUS_PENDING_SIX_TEST_BATCH_REVIEW','current_head':head,'previous_head':BASE,'previous_report_sha256':'3f34239501605f895d50434782a5616d810baa20a7db953881b7e72cfdcc1593'}
v['p5_current_invalidation_qualifying'].update(state='TERMINAL_RED',passed=6402,failed=8,runner_seconds=1796.2,archive_sha256='4b87c073653c9b3040713693f13abf7904ce150c85ac5b29fda2e8ada6c28edb',owned_cleanup=True)
v['p5_current_local_acceptance_A']={'head':BASE,'label':'P5-LOCAL-BRAIN-f58ae3-A','state':'TERMINAL_RED','passed':22,'failed':5,'runner_seconds':222.8,'archive_sha256':'9535d477cc44b1ecf2e9cfe2f64838541c2eeccd66ec8d615f4845b9dc866202','owned_cleanup':True}
v['p5_current_diagnostics'].update(all_terminal=False,current_guard_cost={'head':'752ca78836f9b648b33beb37575df144816e53b3','product_head':BASE,'label':'DIAG-P5-GUARD-COST-752ca7-NB','session':85451,'state':'RUNNING_NOT_QUALIFYING','metadata':'INSIDE_DIAGNOSTIC_PROC_START_END','config':str(A/'guard-cost-current-20261125/NB.json')})
v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING')
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge'])
v=json.loads(p.read_text());v['p5_carrier_pr']['push_state']='PUSHED'
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'changed_source_paths':1,'next':'FIVE_FAILED_CASES_DIAGNOSTIC_AFTER_OFFICIAL_PG','phase_acceptance':False}))
