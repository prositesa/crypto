from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
CALL=BASE/'installed-adbd-invocation-preparation'
ctx=json.loads((BASE/'ACTUAL_ADBD_VERIFICATION_CONTEXT_PROOF.json').read_bytes())
assert ctx['state']=='OWN_CLEAN_DETACHED_CONTEXT_NOW_EXACT_ADBD'
assert ctx['old_all_bytes_recoverable_and_verified'] is True
assert ctx['new_actual_git_zip_and_physical_bytes_exact'] is True
ready_bytes=(CALL/'PROPOSAL_READY.json').read_bytes()
assert hashlib.sha256(ready_bytes).hexdigest()=='a8e68150499f8621c1a2cba3bb268309c3d13c9936b91f979bcc392205b68410'
assert hashlib.sha256((CALL/'run_installed_once.py').read_bytes()).hexdigest()=='961547bacb0e4cf8f23ee7b9c24a14b32a3b99674105b0b363959b6e03ff6a60'
review={
    'status':'CLOSED','blocking_findings':[],
    'reviewer':'Root01a187fc / win-naji',
    'scope':'Whole fixed caller only; official role source/kernel reviews reused, not repeated.',
    'driver_sha256':'961547bacb0e4cf8f23ee7b9c24a14b32a3b99674105b0b363959b6e03ff6a60',
    'source':'adbd532870e8fbaf88617b1a6ae45f988c8f63e9',
    'reviewed':['No args/general command/path/FD API. Actual parser two-choice root-control grammar.',
                'Genuine owned detached Git/common-dir, clean index entries and full2380 physical/frozen archive before and after.',
                'Exact69aa packet and seven artifact bytes/164 inputs before and after.',
                'Exact current19 receipt/log/selection/native result/removed gate before one O_EXCL attempt fence.',
                'Fixed .3 original Gate route, canonical role output directory verified against actual router_role_main and _root_role_cache.',
                'All independent postguards attempted and strict owned summary/18-oracle/nativeRoot/source/scope/retirement checked; no kill/reset/cleanup/retry API.'],
    'conditions':'No invocation until current19 passes with source/archive/native/cleanup proof, actual original target lock is free and reservation is honored. A missing prerequisite leaves the attempt unstarted.',
    'limits':'DATA predicates are not native proof. Full IMAGE/init/slot/phase acceptance remain false. Original180/shared2 belongs to official source, not caller.'
}
(CALL/'INDEPENDENT_CALLER_REVIEW_ROOT.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
status=(
    'Actual Windows host admission passed on source adbd53287. Packet 69aa28db uses 2,380 Git files, 2,379 execution files, 164 producer inputs and the same seven artifact files; the original filter omits only deploy/router/bootstrap.toml. '
    'Source and fixed-caller reviews are closed. Root advanced its own clean detached verification copy to this exact commit after verifying complete recovery of the old 031 bytes. P6 and UID task worktrees were not changed. '
    'The exact current 19 ordinary ARM cases are prepared but unrun. The target turn is reserved after Claude train 5; two earlier attempts were BUSY before tests and do not establish any cleanup or pass. '
    'After qualified 19 passes and a free original lock, the existing one-shot caller may run the fixed installed-role purpose with the original 180-second limit and shared two-second physical containment. No force, foreign adoption or general Root API is allowed. '
    'The original x86 causal four, remedy eleven and E2 peer five remain queued. Full IMAGE, import, initialization, pins, slot, normal startup, phase gates and deployment remain open. '
    'Evidence: ACTUAL_ADBD_VERIFICATION_CONTEXT_PROOF.json and installed-adbd-invocation-preparation/INDEPENDENT_CALLER_REVIEW_ROOT.json in the existing role cache.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: record exact native context and fixed caller review',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 native coordinator / UID author frozen / win-naji):** '+status),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 native coordinator / win-naji | Windows admission, source and fixed-caller reviews pass. Exact detached adbd context is ready. Ordinary ARM19 and installed purpose await the reserved target turn. Full acceptance remains open. |'),
],'- ROOT نسخة الفحص وأمر تشغيل الخزنة صاروا جاهزين ومراجعين. ننتظر دور حاوية اختبار الراوتر للحالات الجديدة ثم التشغيل الفعلي. إصلاح قراءة السجل الكبير ومسار نقل الخزنة مستمران بالتوازي.',cleanup_root_summaries=True)
(CALL/'ROOT_REVIEW_RECORD.json').write_text(json.dumps({'main':main,'review':review,'context':ctx},indent=2)+'\n',encoding='utf-8')
