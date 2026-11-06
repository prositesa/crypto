from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
host=BASE/'windows-host-artifact-capture-20261106'
review={
    'status':'OPEN_ONE_TEST_FIXTURE_FINDING_PRODUCTION_DELTA_NO_CONFIRMED_BLOCKER',
    'reviewer':'Root01a187fc / win-naji',
    'source':'deebee378c372cc6f317874796f52d4805d04061',
    'ready_sha256':'ade79889f90e75279ef1d556e92647183f33275477d2910e2f132f8690ff5515',
    'production_gate_sha256':'1c9fec340a0be21d437890edf9f54e5afed435d2498d5c70c189034f58008d79',
    'findings':[{'id':'HOST-UNIT-GIT-CONTEXT-01','severity':'P2','scope':'New unit fixtures',
                 'issue':'Four new unit functions call actual Git against PROJECT_ROOT, but original Docker/router snapshot prunes .git. These native unit tests would fail at setup rather than exercise intended reader controls.',
                 'required':'Explicit new-tests-only closed DATA Git fixture using the actual captured three helper bytes and public fixed40 head. Refuse unknown requests. Preserve all original117 functions and all new assertions. Genuine committed Git/nativeWindows must remain separate actual host admission.'}],
    'reviewed_production':['POSIX body unchanged except Windows-only dispatch','Captured committed single-head B10/builder/verifier closed dependency imports','Private package prevents ambient sys.path imports; registry restoration preserved','Actual audited B10 share-read held handle and native ChangeTime/birth/write path correlation are consumed','Host head checked before/after capture; no Root permissions, role budgets or target grammar expansion'],
    'native_executed':False,'host_positive_executed':False,'phase_accepted':False,
}
assert hashlib.sha256((host/'SOURCE_READY.json').read_bytes()).hexdigest()==review['ready_sha256']
(host/'INDEPENDENT_HOST_SOURCE_REVIEW_ROOT_OPEN.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
text=(
    'Current ARM artifact packetceaad843 was built once from full2380 source031 and164 exact inputs; retained ARM4 were not rebuilt or retested. '
    'Actual Windows admission exposed the path/FD ctime mismatch. UID host repair source is nowdeebee378; Root found no confirmed production blocker in its captured B10 reader delta, but identified one new unit-fixture Git-context defect before first execution. UID is correcting only that fixture. '
    'First ordinary ARM attempt for eleven031 controls ended BUSY before tests: the original .3 lock belongs to Claude train4-arm. Source/archive held, full2380 versus filtered2379 pack is disclosed; no removal or pass claim is available from this BUSY receipt. '
    'Original Docker old4/new11 and Root peer5 still wait under max6. No owner was cancelled or lock overridden. '
    'After corrected fixture freeze and source review, Root must explicitly qualify new source metadata while proving all164 producer inputs and seven artifact bytes unchanged, then run actual Windows host admission. '
    'Actual installed-role ARM and full IMAGE/init/slot/phase acceptance remain held. Evidence: windows-host-artifact-capture-20261106 and captured-exec-remedy-v1/source-v2/REMEDY-031E/paired-result.json.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
result=helper['update'](ROOT,head,'docs: preserve target BUSY and host fixture review finding',[
    ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / P6 frozen author / UID host repair / win-naji):** '+text),
    ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / P6 author031 / UID host repair / win-naji | Fresh164-input packet retained. Host production repair reviewed; new fixture correction pending. First ordinary ARM11 was BUSY under Claude train4 lock, zero tests. Docker checks still queue. Native installed role and full acceptance held. |'),
],'- ROOT حاوية اختبار الراوتر مشغولة بفحص كلاودي، لذلك محاولة الحالات الجديدة لم تبدأ ولم تُحسب نجاحًا. إصلاح قراءة ملفات ويندوز اجتاز مراجعة الكود، وبقي تصحيح تجهيز اختبار واحد قبل التحقق الفعلي من الحزمة.',cleanup_root_summaries=True)
(host/'BUSY_AND_REVIEW_RECORD.json').write_text(json.dumps({'main':result,'review':review},indent=2)+'\n',encoding='utf-8')
