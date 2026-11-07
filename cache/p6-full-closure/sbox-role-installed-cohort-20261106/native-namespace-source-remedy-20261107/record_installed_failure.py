from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
attempt=q/'installed-purpose-proposal-v1'; result=json.loads((attempt/'RESULT.json').read_text(encoding='utf-8'))
assert result['state']=='RED_OR_HELD' and result['exit']==3
assert result['source_before']==result['source_after'] and result['packet_before']==result['packet_after']
assert result['caller_sha256_before']==result['caller_sha256_after']=='44ea5895d7ff7438efad66c5baed1f0e34deea5e678aab3368dfe981165e1e0c'
claim={'status':'EXACT_INSTALLED_JOB_PATH_FAILURE_REPAIR_CLAIM_BEFORE_SOURCE',
 'owner':'E11 source author / Root independent reviewer / win-naji',
 'branch':'codex/p6-arm-installed-role-control / existing PR140',
 'base_source':'859dd2cfff3fb5925b99cfb1a58686af33fd8a19',
 'source_files':['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'],
 'failure':'Actual authenticated bootstrap reached fixed candidate exec, then router_role_inner_main called load_job(base / source), a directory. The real job is the authenticated source/job.json. UsageError exit3 occurs before inner owner/flock/fence/native case; cleaner correctly refuses absent final namespace census.',
 'raw_sha256':'c4215b826542803c6fa6d39384020c2d1f3b74295e99fb3c4be7d5df64574b04',
 'scope':'Correct only fixed authenticated job leaf using existing ROUTER_JOB constant; meaningful real-loader regression before privileged case boundary. Preserve every original Root/target/job grammar/PID/birth/180 timerfd/native scope/lock/fence/pidfd/reap/census check. No general path argument or fallback.',
 'limits':'One attempted run is retained RED, no replay. New source needs exact-source review/affected tests/new genuine source binding and a separately reviewed new attempt. No cleanup/adoption/synthesis for either failed native run.',
 'old_ownerless_run_retirement':'UNCONFIRMED',
 'new_failed_run':'P6-ROLE-NAMESPACE-859DD-ARM--role-5e234a21b519ebe327c90decb25882fb',
 'new_failed_run_retirement':'UNCONFIRMED; do not delete/reset/sweep',
 'phase_accepted':False}
(q/'JOB_DOCUMENT_PATH_REPAIR_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
status=('The ONE installed ARM attempt on859dd is terminal RED/INFRA exit3, not native case acceptance. '
 'Raw c4215b826542803c6fa6d39384020c2d1f3b74295e99fb3c4be7d5df64574b04 and complete caller RESULT are preserved under installed-purpose-proposal-v1. '
 'Caller SHA/source HEAD/index/all physical files/frozen ZIP/packet before-after held. '
 'Concrete source cause: router_role_inner_main loads the authenticated source directory instead of its job.json leaf, so UsageError occurs before inner owner/flock/fence/native case. '
 'Cleanup then refuses absent namespace-census.json. The new failed run5e234a21 and the older adbd ownerless run remain retirement UNCONFIRMED; no deletion, adoption, owner synthesis, reset or replay. '
 'E11 now owns the exact fixed-job-leaf repair and real-loader regression in the existing Gate/router test lease, claimed in JOB_DOCUMENT_PATH_REPAIR_CLAIM.json before edits; Root independently reviews it. '
 'Existing namespace source review, genuine164-input/seven-artifact binding and actual ARM35 component observations remain bounded separate evidence. Generic ARM35 outer false is retained and no pytest-leg/phase claim is made. '
 'Next: correct actual source, affected meaningful check, fresh genuine source binding, independent review and separately released new installed attempt. '
 'Disjoint IMAGE policy source and actual E17 work continue; PR142 full gate4531 remains active. Full5/6 acceptance/merge/release remain open.')
for work in (root/'.claude/worktrees/p6-arm-installed-role',root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
    record.update(work,head,'docs: preserve installed job-path failure and claim its concrete source repair',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |'),
    ],'- ROOT تجربة تشغيل الصلاحيات كشفت مسارًا خاطئًا لملف التشغيل قبل الفحص الفعلي؛ حُفظ الإخفاق، وتصحيح سببه الفعلي مسند الآن. العمل المتوازي مستمر، ولا قبول نهائي لهذه التجربة.',True)
