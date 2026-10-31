from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';HERE=Path(__file__).resolve().parent;DEST=HERE/'native-test-repair-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')=='79f3e5f091578c78828340ea9ceeb5d5ee90b05e' and not git('status','--porcelain')
result=ROOT/'.cache/p6-cancel-lifetime1/P6-CANCEL-LIFETIME-FIRST20-AFFECTED-result.json';d=json.loads(result.read_text(encoding='utf-8'));report=d['summary']['steps']['pytest-B']['report']
assert report['outcomes']=={'failed':22,'passed':36} and d['before']==d['after']==[] and d['image_before']==d['image_after']
DEST.mkdir();files=['tests/unit/brain/test_status_cancel_cleanup_lifetime.py','tests/unit/service/test_brain_account_status_transport.py']
claim=dict(format='p6.actual-failed-test-repair.v1',owner='ROOT01a187fc/win-naji',source=git('rev-parse','HEAD'),first_result_sha256=sha(result),first_raw_sha256=d['log_sha256'],actual_outcomes=report['outcomes'],actual_failures=report['failures'],source_ZIP_image_brackets_held=True,files_before={f:sha(WORK/f) for f in files},scope='ONLY newsharedcancel helper removes invalid extraaccount field fromexistingclosedSIGNIN_CANCEL schema (session_id only), andthreeactualfailedoldtestfunctions adapttoexplicitlifetime/cleanup contract. Preserveorstrengthen all identity/UNKNOWN/no-positive/expiry/ACK/admission assertions, budgets and payloads. Runtime02cd/Root/auth/codec/production unchanged.',old_functions=['test_cancelled_status_rejects_late_report_done_and_wrong_session_ack','test_eof_fresh_hello_new_sid_and_elapsed_time_never_clear_unknown_work','test_actual_intent_expiry_never_executes_unsent_or_clears_sent_work'],new_checks='Keep bothlatecleanreport andrealmatchedACK paths, wrong-session refusal, DONE_OKrefusedbefore/aftercleanup/no completedreceipt; UNKNOWN/expiredsent retainsidenticaloriginalpermit, knownunsent stillretired; originalexpiry notrenewed.',review='Same integratedSourceRuntime02cd review9d82421aCLOSED0; IR26 actualRootcausalwitness/nativeacceptance remainsOPEN. No pytest/production weakening orskip.',next='Statics2/AST proof, frozenrerunONLY19newpreviousfailedcases+changedold3functions(4→5cases) andactuallyaffected sourceText ifneeded. Earlier36passes stayonoriginalsource, no blanketfullgateGREEN.',phase_ready=False)
(DEST/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
for name in files:
    p=DEST/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((WORK/name).read_bytes())
pin=sha(DEST/'CLAIM.json');p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P6 integrated startup CURRENT CLAIM'):
        lines[i]+=' ACTUALFIRSTcancelnative79f/2178/ZIP1476d5f7 RED36PASS22FAIL/raw0673dd3b, sourceZIP/image/collectionheld. 19newfails shareinvalidextraaccount fieldinSIGNIN_CANCEL DATAhelper; threeoldfails areexplicitlate-report/retainedUNKNOWN/expiredsent assertions. Originalfailurespreserved. Test-onlyrepairclaimed'+pin+' BEFOREedit, Runtime02cd/Root unchanged. SameIR26source-remedyreview9d82421aCLOSED0; actualRootcausalwitnessOPEN. NEXT validhelper+strongeroldcleanup/identity/UNKNOWN assertions, failed/changedscopeonly.'
    if line.startswith('| P6 R12 cancellation context lifetime |'):
        lines[i]='| P6 R12 cancellation context lifetime | ROOT01a187fc / win-naji | SOURCE02cdreview9d82421aCLOSED0, actualfirstnative79f/2178 RED36PASS22FAIL:19newbadAdminActionhelper+3oldexpectationfailures, productionfences unchanged. Test-onlyrepairclaim'+pin[:16]+' beforeedits tohelper+3oldfunctions, preserveallunknown/identity/no-positive/budgetguards; rerunfailed/changedscopeonly. Rootcausalwitness/target/fullphaseOPEN. |'
    if line.startswith('- 2026-10-30 (ROOT '):lines[i]+=' P6cancelactualfirst36PASS22FAIL(source79f/2178/raw0673), test-onlyhelper/3oldfunc repairclaimed'+pin[:16]+'; runtime02cdsource-reviewCLOSED0, actualRootwitnessOPEN. P5StoreReads3filesREADY9e292e36/statics/no native.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): preserve cancellation test failures and claim narrow repair'],['git','push','origin','claude/p6-attestd-runkinds']):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps({'claim':pin,'head':git('rev-parse','HEAD'),'runtime_unchanged':sha(WORK/'src/trader/agent/brain/runtime.py')}),flush=True)
