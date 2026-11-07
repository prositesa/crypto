from pathlib import Path
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
result=json.loads((R/'.cache/async1cb-failed1/RESULT.json').read_text(encoding='utf-8'))
assert result['qualified'] is True and result['actual_report']['outcomes']=={'passed':1}
assert result['after']==result['monitor_errors']==result['own_remaining_containers']==[]
assert result['raw_log_sha256']=='3c95232ba3ec7393e322701467235d89ff233ccc5032d4cfa7109d63449e266c'
(Q/'FAILED1_CLONE_FIXTURE_QUALIFICATION.json').write_text(json.dumps(result|{'only_failed1_rerun':True,'original35_retained':True,'fresh36_claim':False,'product_exact':'91d17a576','K3_review':'OPEN1 separate source successor next'},indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
status=('Source91d originalfirst36 remains35PASS1fixtureFAIL/rawadcc00ea. Test-only source1cbb failed1 now strict1PASS/raw3c95232b/all2478+ZIPa56bdbaa/source/index/physical/caller/image guards and CID0. Original35 and failedfixture preserved; no fresh36 or product-readiness claim. Actual one integrated review b61e OPEN1: original current uncertainty predicate must be sampled after new publication/claim awaits. CLAIM BEFORE NEW SOURCE: SAME branch/task/worktree, Root owns engine.py/tools.py/system.py and existing two new whole-test files; E11 /root/e11_integrated_review on win-naji owns ONLY execution/dispatch.py optional DispatchUncertainty port plus post-async-TX2 refusal guard, and NEW tests/unit/execution/test_async_dispatch_uncertainty.py. Proposed dispatch keyword uncertainty:DispatchUncertainty|None=None, actual same Engine uncertainty metadata, no boolean receipt/permission. After claimedTrue and original time checks, invalid current uncertainty => honest CLAIMED_NOT_SENT/SENT hold, never O2/retry/POST. Legacy callers with no port unchanged. Root supplies actual same port from primary/SYSTEM dispatch and fixes TX1/slice post-await checks separately. No current H5 row edit delegated; report actual broken anchor. Each preserves other owner uncommitted files; E11 commits only owned files+freshHF first, Root stages own files only after that checkpoint, no concurrentindex mutation. Nativefreeze waits for completecleancombinedHEAD. All requiredSource/retirement/affected controls/review/fullgates/ARM/MAIN/factory/phase5/6 remainOPEN.')
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]='- **ROOT native async publication seam CURRENT:** '+status
    if x.startswith('| Native async publication seam |'):lines[i]='| Native async publication seam | Root01a187fc + E11 dispatch sublease / win-naji | '+status+' |'
i=lines.index('## Summary for the user')
lines.insert(i+2,'- حالة توقع نسخة التحقق المعادة نجحت وحدها مع ثبات المصدر؛ الـ٣٥ السابقة محفوظة، ولا تسمية نجاح شامل جديد. إصلاح فحص الساعة بعد الانتظار موزع داخل الفرع نفسه بين Root وE11 بملفات منفصلة.')
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: record isolated clone control and claim disjoint dispatch clock guard'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
