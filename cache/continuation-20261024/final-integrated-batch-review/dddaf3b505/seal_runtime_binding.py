"""Read already completed native evidence only, without project imports/execution."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
FINAL=CACHE/'linux-archives/P4-R12-FINAL'
A70=CACHE/'linux-archives/P4-INTEGRATED-A70'
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
manifest_path=FINAL/'manifest.json'
manifest=load(manifest_path)
assert sha(manifest_path)=='3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783'
assert manifest['head']=='dddaf3b50576d68acd9c160b73c90c92e42835b2'
assert len(manifest['files'])==1278
assert all(sha(FINAL/'source'/p)==h for p,h in manifest['files'].items())
before=load(A70/'manifest.json')['files']
assert set(before)==set(manifest['files'])
delta={p:{'A70':h,'FINAL':manifest['files'][p]} for p,h in before.items() if manifest['files'][p]!=h}
clock_path=CACHE/'r12-clock-repair/final-verification.json'
meter_path=CACHE/'r12-lifetime-weight-proposal/final/native-verification.json'
public_path=CACHE/'r12-public-smoke-lifetime/runs/P4-R12-PUBLIC-FINAL/actual/result.json'
clock,meter,public=map(load,(clock_path,meter_path,public_path))
assert sha(clock_path)=='64b33abec19737bfd5358a774f809daeffd93a29a669110b8afa44a7b1e23da5'
assert sha(meter_path)=='ca99b3257f7cd698e57296bcc77a57e888a13c8a25a9dcb8c4a320ba9f4d87b4'
assert sha(public_path)=='cce277ac3450b09331bb7832049bfb7cb7a84e72a70e95effe229b332a30d78a'
assert clock['native_report']['outcomes']=={'passed':2} and clock['native_report']['exit_status']==0
assert clock['all_1278_source_files_unchanged'] and clock['head']==manifest['head']
assert meter['native']['passed']==16 and meter['native']['failed']==meter['native']['skipped']==0
assert all(sha(ROOT/p)==h for p,h in meter['artifacts'].items())
assert all(manifest['files'][p]==h for p,h in meter['owned_source_test_pins'].items())
assert all(manifest['files'][p]==h for p,h in clock['source_pins'].items())
assert public['actual_cli_exit']==1 and public['all_source_files_unchanged'] and public['source_head']==manifest['head']
assert public['source_before']['sha256']==public['source_after']['sha256']
for key in ['raw_log','source_before','source_after','runner','plan','manifest']:
    assert sha(Path(public[key]['path']))==public[key]['sha256']
for proof in public['lifetime_metric_source_proof']['native_focused_evidence']:
    assert sha(Path(proof['path']))==proof['sha256']
raw=Path(public['raw_log']['path']).read_bytes()
assert raw.isascii()
text=raw.decode('ascii')
assert 'decision: REJECTED' in text and 'request weight used: 56' in text
assert public['printed_lifetime_charged_weight']==public['whole_run_cumulative_weight']==56
assert public['whole_run_cumulative_weight_supported'] is True
assert public['whole_run_below40_supported'] is False
assert public['actual_native_gate_result']['steps']['run']=={'exit':1,'seconds':147.2,'tail':''}
assert 'RISK.STALE_INTENT' in text and 'RISK.INSTRUMENT_UNMAPPED' in text

result={
 'status':'FINAL_BATCH_COMPLETED_CLOCK_METER_PUBLIC_EVIDENCE_REBOUND_GATES_OPEN',
 'final_head':manifest['head'],'final_manifest_sha256':sha(manifest_path),
 'all1278_final_archive_files_rehashed':True,'A70_to_final_changed_files':delta,
 'clock2':{'receipt':str(clock_path),'sha256':sha(clock_path),'passed':2,'actual_cases':clock['cases'],
   'native_log_sha256':clock['native_log_sha256'],'all1278unchanged':True,
   'meaning':'Exact supported SystemClock/native repository.invalidate: actual native refresh reaches a computed preview; unavailable public-time endpoint remains not-run4. This is not proof of elapsed expiry or the original A70 reasonforclockNone.'},
 'meter16':{'receipt':str(meter_path),'sha256':sha(meter_path),'passed':16,'new':8,'directly_affected_existing':8,
   'native_original_head':meter['head'],'source_and_test_pins_exact_final':meter['owned_source_test_pins'],
   'all_author_artifact_pins_checked':True,'meaning':'Real admission/refund/expiry/sharedFUTURES-COIN_M/fault-phase cases, nativeLinux3.14.8. Independent source reversible AST proof retains quotas and old32 testoracles. Original runsource7afc remains sourcebounded and exacttwo-owned-paths rebound, not rerun.'},
 'public_actual':{'receipt':str(public_path),'sha256':sha(public_path),'exit':1,'decision':'REJECTED',
   'native_seconds':147.2,'weight':56,'weight_under40':False,'ASCII':True,'source_files':1278,'source_unchanged':True,
   'actual_codes_include':['RISK.STALE_INTENT','RISK.CALC_FAILURE','RISK.LIQUIDITY_UNKNOWN','RISK.INSTRUMENT_UNMAPPED'],
   'actual_gaps':['rolling24hquotevolume','lasttradeprice','independentfundingpair','risk_listing TIMEOUT','schedule TIMEOUT','klines TIMEOUT','depth TIMEOUT'],
   'meaning':'Unwrapped real native CLI prints its actual engine verdict and final native lifetimecounter. Validity/limit codes make realREJECTED1 correct; exit3 is reserved only for unverifiable-input-only verdicts. No approval is forged and no failure-to-run4 is remapped. No explicit child sys.modules/module.__file__ transcript isclaimed: source/install/cwd manifest and raw native steps are actual provenance.',
   'weight_expectation':'Measured56 does not meet PLAN expectedbelow40. This is a reportable engineering expectation deviation, not a request to change quota, ledger, limits, timeout or verdict. The mandatory measured-run evidence exists; final report must not claim below40 or full production-input readiness.'},
 'existing_A70_ARM_and_thorough_rebind_reasoning':[
   'All13 final financialsource/test pins, all18 protected guardoracles/manifest and all current architecture/config/invariant definition files are exactA70 as sealedsource-review. No financial producer or property input/oracle/profile changed.',
   'The later native budget instrumentation reduces exactly to old quota/window/refund removal AST and preserves Ticket public ABI, confirmed by16 nativecases. Clock-refresh path belongs only to R12 publicwiring; direct domain property/golden/Fraction evaluation does not call this new helper.',
   'Therefore already completed A70 ARM1102 is source-bound reusable cross-architecture evidence with this explicit delta reasoning. Current A70 thorough actual40property statistics still must be observed terminal and audited; do not call it executed onFINAL or repeat solely to change its source label.',
 ],
 'remaining_open':['Finalcoherent same-tree authoritative gatepair','Current40properties actual10000passing terminalstats','Final report records56 expectationmiss and originalmissingfacts','Original1031 dispositions/source rebind and one finalbatch acceptance publication'],
 'preserved_history':['A70public119.4s/EXIT4/weightUNKNOWN remainsunchanged','Unsupported customclock trial retains raw3PASS/1FAIL, no false productfailure','Native13 earlierpublic boundary and earlierlimits0 notrerun','Original1005native mutation snapshots/statuses notrelabeled'],
 'execution':{'tests':0,'native_processes':0,'network':0,'mutants':0,'project_imports':0,'git_or_tracked_writes':0},
 'phase_acceptance':False}
out=HERE/'runtime-evidence-review.json'
out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'delta_files':list(delta),'public_weight':56,'gates':'OPEN'}))
