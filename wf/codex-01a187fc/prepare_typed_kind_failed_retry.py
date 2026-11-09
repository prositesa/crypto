from pathlib import Path
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
P=(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1').resolve()
assert P.is_relative_to(R.resolve()); P=Path('\\\\?\\'+str(P))
label='DIAG-PRIMARY-KIND-C703-ARM-A'
run=R/'.claude/worktrees/run-primary-typed-kind-c703-arm/.cache/linux-gate'/label/'run-0001'
receipts=R/'.cache/integration/receipts'
receipt=json.loads((receipts/(label+'.json')).read_text(encoding='utf-8'))
summary=json.loads((run/'summary.json').read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==1
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes']=={'failed':1}
raw=(run/'router-pytest-A.log').read_bytes()
assert 'usdm_funding_history: TIMEOUT' in raw.decode('utf-8')
assert 'typed_kind_cost=' not in raw.decode('utf-8')
for name,suffix in [('router-pytest-A.log','.raw.log'),('summary.json','.RESULT.json'),('router-result.json','.native-result.json'),('failures.json','.failures.json'),('observed-results.json','.observed-results.json')]:
    data=(run/name).read_bytes(); dst=receipts/(label+suffix)
    if dst.exists(): assert dst.read_bytes()==data
    else: dst.write_bytes(data)
result={'grade':'ACTUAL_NATIVE_FAILED_INITIAL_SETUP_BEFORE_COLLECTOR_UNQUALIFIED_MEASUREMENT','head':receipt['before']['head'],'pytest_seconds':45.56,'stage_seconds':49.0,'source':'PROVEN_CLEAN_AND_UNCHANGED','run_removed':True,'outcomes':{'failed':1},'cause_boundary':'Initial actualGENESIS preparation usdm_funding_history TIMEOUT afterwrite before controlledmanualchain/probecontext was entered. Typedkindcollector neverinstalled; no zero/measuredkind/CPU inference.','raw_sha256':hashlib.sha256(raw).hexdigest(),'next':'ONE fresh exactfailed-selector retry to reach currentlyunmeasuredtarget; same frozen source/tool/limits, original failure preserved. If pretarget failure repeats, diagnose that upstream scope rather than repeatedretries.','not_claimed':'No transient/external solecause proof, no nativeP4/order/result/default/phase acceptance.'}
(P/'ROOT_NATIVE_RUN1_UNREACHED_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
driver=R/'_wf/codex-01a187fc/start_typed_kind_native.py'
source=driver.read_text(encoding='utf-8')
arch=P/'RUN1_DRIVER.py'
if arch.exists(): assert arch.read_bytes()==driver.read_bytes()
else: arch.write_bytes(driver.read_bytes())
assert source.count("run-primary-typed-kind-c703-arm")==2
source=source.replace('run-primary-typed-kind-c703-arm','run-primary-typed-kind-c703-r2-arm')
assert source.count('DIAG-PRIMARY-KIND-C703-ARM-A')==1
source=source.replace('DIAG-PRIMARY-KIND-C703-ARM-A','DIAG-PRIMARY-KIND-C703-R2-ARM-A')
source=source.replace("(P/'ROOT_FINITE_REVIEW_AND_NATIVE_START.json')", "(P/'ROOT_R2_FINITE_REVIEW_AND_NATIVE_START.json')")
source=source.replace("(P/'ROOT_NATIVE_KIND_OUTER.stdout.log')", "(P/'ROOT_NATIVE_KIND_R2_OUTER.stdout.log')").replace("(P/'ROOT_NATIVE_KIND_OUTER.stderr.log')", "(P/'ROOT_NATIVE_KIND_R2_OUTER.stderr.log')")
needle="entry=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: "
assert needle in source
source=source.replace(needle,needle+'R2 EXACTFAILEDscope only: R1 actual45.56s initialfunding-historyTIMEOUT beforecollectorinstalled, no typekinddata; fullraw/source/CLEAN/removed saved ROOT_NATIVE_RUN1_UNREACHED_RESULT. SameSource/code/budgets, no GREENreplay/warmup/numericrelaxation or soletransientcauseclaim. ONE fresh retry toreachunmeasuredtarget; repeatedpretargetfailurewillbetriagedupstream, notlooped. ',1)
target=R/'_wf/codex-01a187fc/start_typed_kind_native_r2.py'
assert not target.exists(); target.write_text(source,encoding='utf-8',newline='\n')
print('R1_FAILED_UNREACHED_TARGET_PRESERVED; FRESH_EXACT_FAILED_SCOPE_DRIVER_READY')
