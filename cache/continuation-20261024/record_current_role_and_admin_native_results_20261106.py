from pathlib import Path
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
ROLE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
checks=ROLE/'official-arm-proposal-v1/source-v1/captured-exec-remedy-v1/source-v2'
fixed=json.loads((checks/'REMEDY_TERMINAL_11.json').read_bytes())
causal=json.loads((checks/'CAUSAL_TERMINAL_4FAIL.json').read_bytes())
admin=ROOT/'.cache/p6-full-closure/p5-admin-audit-snapshot-20261106'
old=json.loads((admin/'ORIGINAL_CAUSAL_TERMINAL.json').read_bytes())
assert fixed['passed']==11 and fixed['failed']==0 and fixed['removed'] is True
assert causal['failed']==4 and causal['removed'] is True
assert old['production_source_unchanged_from_base'] is True and old['native_exit']==1
role=(
    'The source 031 changed controls now pass all eleven x86 cases with source, archive, index, image and owned-container cleanup held. Raw dcb4181d is preserved. '
    'The separate old-source causal experiment failed all four intended stale-pyc/path cases, raw b353ca33. Its composed old source plus new whole fixture is explicitly not an all-Git source, and is not acceptance. The prior 130 passes were not repeated. Draft PR140 records this source work. '
    'The current adbd Windows host admission, source reviews and one-shot caller review are closed. Its exact detached verification context and packet 69aa28db are ready; the source 031 eleven passes do not qualify the later host union. '
    'Current 19 ordinary ARM controls remain unrun, waiting for the reserved turn after Claude train 5. Only their qualified pass and a free original lock may release the fixed installed-role purpose. '
    'Full IMAGE, import, initialization, pins, slot, normal startup, whole phase gates and deployment remain open. Root owns the target coordinator while P6 corrects the separate PR134 functional fixtures.'
)
audit=(
    'The original product regression is now reproduced with a real SystemClock and 20,000 committed audit rows: the actual service orders request returned UNAVAILABLE. This is one failed case, not setup failure or missing new API. Source 2165, ZIP a403a0fa, image and cleanup held; raw dcf0dbf5. The adapter hides the inner exception, so no raw exception cause is inferred. '
    'UID has pushed a native verified-prefix source candidate on Draft PR141, based on train 6. Product read budget remains 500 ms, row verification and all 190 old assertions are preserved, and the permanent functional-wait/hardening rules are recorded. '
    'Root review identified a genuine nested same-writer call issue: an inner work exit during a valid outer transaction permanently disables the prefix. A depth-based follow-up and a real long-history nested-call control are prepared. Candidate source is not accepted. '
    'If its first ten-case run is still unstarted, UID may preserve and end only that own queue before adopting the coherent fix; no completed test is replayed. Current full gates, integrated review and train 6 merge remain held. The independent socketTimeout debt is unchanged.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: record causal failures and bounded native repair evidence',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / target coordinator / P6 successor / win-naji):** '+role),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / target coordinator / win-naji; PR140 DRAFT | Source 031 changed11 PASS; old composed causal4 FAIL, both preserved. Current adbd host/caller ready; ordinary ARM19 and installed purpose await target turn. Full phase acceptance open. |'),
    ('- **P5 actual admin read isolation INTEGRATED CURRENT','- **P5 actual admin read isolation INTEGRATED CURRENT (Root01a187fc / UID source repair / win-naji; PR141 DRAFT):** '+audit),
    ('| P5 actual admin read isolation |','| P5 actual admin read isolation | Root01a187fc / UID author / win-naji; PR108 + PR141 DRAFT | Real-clock original20k service regression reproduced, source/cleanup held. Prefix candidate and nested-call follow-up under review; product500ms fixed. Current checks/review/merge remain open. |'),
],'- ROOT ثبتت مشكلة قراءة السجل الكبير باختبار فعلي، والإصلاح قيد المراجعة. إصلاح أداة فحص الخزنة اجتاز ١١ حالة جديدة؛ اختبارات الراوتر والتشغيل النهائي والنقل ما زالت مفتوحة.',cleanup_root_summaries=True)
(admin/'CURRENT_NATIVE_RESULTS_RECORD.json').write_text(json.dumps({'main':main,'role_fixed':fixed,'old_role_causal':causal,'old_admin_causal':old},indent=2)+'\n',encoding='utf-8')
