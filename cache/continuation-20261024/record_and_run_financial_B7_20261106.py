from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/financial-facade-v1'
A=B/'native-preparation/B7-PR95-5d9315-PR92-86e948'
assert hashlib.sha256((A/'manifest.json').read_bytes()).hexdigest()=='da4910f68906fa7fb0a215990d8103125e259d03eec30f04840ebaf6261f5a04'
plan=json.loads((A/'RUN_PLAN.json').read_text(encoding='utf-8'))
assert plan['expected_cases']==7
assert hashlib.sha256(Path(plan['argv'][3]).read_bytes()).hexdigest()==plan['runner_sha256']
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
status=('SAMEclaimedGoalB FinancialOwner source54ff2169/test372c2e24 andintegratedreview74a63 CLOSED0SOURCE reused; no source rewrite. '
 'ActualPR95 head5d9315c6 full2047Gitfiles+exactPR92 committedretained_job aa965 +EXACTtwo Bfiles compose2050 withONLY3declared overlays, allothersPR95byteexact; originalZIP0e71887a/fullGitblobmapping retained, all_git_blobs_match=false explicit. '
 'Currentreportkey exec.report_wait_ms registeredactual8000; genuine5PR95configpins91c2/8363/ac974/45eb/a5ae qualified71c2c9 vsnewE11 controls, no stale44ae/a84/117 wholefile replacement. '
 'Immutablemanifestda4910f6/FREEZE233e5623/ZIP66e4d3d5; literalAST3selectors→declared7cases/requestpreflight held. NEXT RUNNINGscheduledexistingunchangedfrozen_native367ed undermax6 x86B P5-FINANCIAL-OWNER-B7-PR95-X86; verifyactual7PASS+strictzeroother/source+ZIP+image+cleanup beforeboundedqualification. '
 'No RetainedJob8/62 oroldnative11 replay, no ARM/fullgate/currentcommittedcomposition/mergeapproval inferred. GoalA PR92 actual86e948 original8EACH+newaffectedarchitectureARM62/6df4 reused, fullcurrentx86/gateOPEN. '
 'ActualNativeOmsRuntime139/c5c52226 native10UNRUN; completeactualRiskCore→OMS→FinancialOwner→Engine/app AsyncExitStack binding plusretainedphysicalpoolreap BEFOREStore disposal/gates/review/merges/deploy/fullE17/full5/6remainOPEN. '
 'Preservefull originalfinancialtransaction/zeroargpostcommitfence/lockorder; no retries/budgetrelaxation/exchange signing orLIVE authority.')
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: qualify preserved FinancialOwner B7 prototype and schedule native scope',[
 ('- **P5 E17 async native-job / financial facade goals CLAIM','- **P5 E17 async native-job / financial facade goals CLAIM (Root01a187fc / win-naji):** '+status),
 ('| P5 E17 async financial publication ownership |','| P5 E17 async financial publication ownership | Root01a187fc / win-naji | '+status+' |')],
 '- ROOT جُهّز FinancialOwnerB من مصدره المحفوظ مع إعداداته الفعلية وRetainedJob، بثلاث إضافات معلنة على لقطة Git كاملة. سيُشغّل النطاق السباعي فقط على Linux المحلي؛ ربط Engine وإغلاق دورة حياة العامل قبل Store ما زالا مطلوبين.',cleanup_root_summaries=True)
(A/'ROOT_NATIVE_DISPATCH.json').write_text(json.dumps({'main_claim':head,'argv':plan['argv'],
 'state':'AUTHORIZED_EXISTING_FOCUSED_DRIVER_ONCE','cases_expected':7,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
subprocess.run(plan['argv'],cwd=R,check=True)
