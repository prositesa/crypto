"""Seal one batch review checkpoint; terminal gates remain separate owner evidence."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text(encoding='utf-8'))
names=['source-review.json','runtime-evidence-review.json','phase-exit-workflow.json','original1031-disposition-review.json']
receipts={n:load(HERE/n) for n in names}
assert receipts['source-review.json']['source_issues']==[]
assert receipts['original1031-disposition-review.json']['counts']['unresolved_original_rows']==0
snapshot={
 'status':'ONE_FINAL_INTEGRATED_BATCH_SOURCE_AND_COMPLETED_EVIDENCE_REVIEWED_REQUIRED_GATES_PENDING',
 'observed_utc':datetime.now(timezone.utc).isoformat(),
 'candidate_head':'dddaf3b50576d68acd9c160b73c90c92e42835b2',
 'final_archive':'C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-R12-FINAL',
 'manifest_sha256':'3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783',
 'files_rehashed':1278,
 'review_receipts':{n:sha(HERE/n) for n in names},
 'source_issues':[],
 'closed_scope':[
   'Only integrated new clock/cumulative weight/after-resource-teardown boundaries reviewed; prior guard/KR12/H4 source/cause reviews reused explicitly, no passed cohort reread or runtime replay.',
   'All13 KR12 financial source/test pins, original18 protected independent guard/manifest pins and source scope/invariant/API files exactA70; exactly2 production+3test+2doc manifest deltas.',
   'Native2 corrected-clock cases and native16 cumulative meter cases consumed with actual receipts/artifact/source checks. Later actual unwrapped public CLI1 nativeREJECTED/147.2s/weight56 sourcebound to final all1278 unchanged.',
   'All1031 original mutation metadata rows reconciled:1015 covered,14 equivalences,2 approved supersessions.984 taskfault payloads+20 own+1 INDEP02=1005 distinct accepted complete payloads; aliases/fourspellings preserve obligations without inventedcredit.',
   'Exact existing pure phase-exit workflow and fiveboolean results documented, no invented writer/API call or settings shortcut.',
 ],
 'report_final_update_requirements':[
   'Use finalddd source/manifest and actual required gate receipts, not onlyA70 orsource0691 while saying finalGREEN.',
   'Replace pending public result prose with actualREJECTED1/147.2s/56. State expectedbelow40 was NOTmet, three original production observation gaps and four native optionalTIMEOUTs remain. No approval/production-readiness orbelow40 claim.',
   'Clock regression uses supported SystemClock/native repository.invalidate, not a proved literal elapsedexpiry or explanation of originalA70 clockNone. Unavailable endpoint stillCLI4; allold failed/unsupported trials retained.',
   'ARM1102 remains proven onA70 plus explicit unchangedfinancial/scanner/guard and reversiblequota delta reasoning; do not relabel it a freshDDD execution.',
   'Thorough counts cover40 current @given functions (22math+12limits+6gates), not only old36. Only actual terminal10000passing stats justify property_cases=true.',
   'Do not repeat staleCTXholds as remaining debt: all4 actual acceptednativeCTX faults are present. Keep current remaining_scope/acceptance conditional until final gates/statistics/publication satisfied.',
 ],
 'still_required_actual_evidence':[
   'Two authoritative gate passes on one coherent frozen candidate; exact ledger fingerprints/current newfailureaudit and immutable source proof.',
   'Terminal thorough actual40property counts/stopreasons/pins, then explicit final-source applicability adoption.',
   'Final current report, original-obligation/fullkill-disposition publication and phase-exit results evaluated against actual evidence.',
 ],
 'authority_boundaries':[
   'Latestuser canceled per-slice blocking; this is the one combined review checkpoint, not a new sequence of per-slice waits.',
   'Once allrequired actualevidence is complete, parent may close this one batch and publish formal acceptance/merge automatically under standingauthorization. No routine permission question or manual-usermerge wait is introduced.',
   'No gate, actual counts, quota, risk limit, LIVE lock, default freshness/timeout or signed credential boundary was weakened.',
 ],
 'execution':{'project_imports':0,'tests':0,'native_processes':0,'network':0,'mutants':0,'git_or_tracked_writes':0},
 'batch_formal_closed':False,'phase_acceptance':False,
}
out=HERE/'batch-review-snapshot.json'
out.write_text(json.dumps(snapshot,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'source_issues':0,'formal_closed':False}))
