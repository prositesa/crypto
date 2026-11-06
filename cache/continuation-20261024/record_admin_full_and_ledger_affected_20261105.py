from pathlib import Path
import hashlib
import json
import runpy
import shutil

ROOT=Path('C:/Users/NSDAA/CRYPTO')
ARCH=ROOT/'.cache/continuation-20261024/linux-archives/P5-ADMIN-CURRENT-FULL-20261105'
RAW=ARCH/'source/.cache/linux-gate/P5-ADMIN-CURRENT-FULL-20261105/run-0001'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
manifest=json.loads((ARCH/'manifest.json').read_text(encoding='utf-8'))
result=json.loads((ARCH/'gate-P5-ADMIN-CURRENT-FULL-20261105-result.json').read_text(encoding='utf-8'))
summary=json.loads((RAW/'summary.json').read_text(encoding='utf-8'))
assert result['exit']==result['acceptance_exit']==1 and result['source_unchanged'] is True
assert summary['verdict']=='RED'
assert summary['counts']=={'pytest-A':{'failed':3,'passed':48152,'skipped':1},'pytest-B':{'passed':48155,'skipped':1}}
assert sha(ARCH/'source.zip')==manifest['archive_sha256']
assert all(sha(ARCH/'source'/n)==d for n,d in manifest['files'].items())
out=ARCH/'full-terminal';out.mkdir()
for name in ('summary.json','failures.json','observed-results.json','pytest-A.log','pytest-B.log','tools.log'):
    shutil.copy2(RAW/name,out/name)
proof={'state':'FULL_AUTHORITATIVE_RED; no phase/merge/release acceptance','head':manifest['head'],
       'archive_sha256':manifest['archive_sha256'],'file_count':len(manifest['files']),
       'whole_runner':result,'summary':summary,'source_archive_pins_held_at_record':True,
       'cause':'UNKNOWN. No attribution to Admin, source, environment or load. LegB clean is not cause resolution.',
       'next':'Read-only exact failing-scope/native socket and normalized Store exception context diagnosis before any new diagnostic/source lease; preserve raw fail and all original assertions.'}
(out/'FULL_TERMINAL.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'))
update,checked=api['update'],api['checked']
status=('**P5 actual admin read isolation INTEGRATED CURRENT (Root01a187fc / win-naji; PR108DRAFT):** '
        'Frozen b44e8a8dd/2066ZIP44cf5121; all14 source/test pins exactc161; mainPR110/111 inputs qualified5ca6 and11architecture PASS EACH5397/dba2. '
        'Actual FULL current gate TERMINAL RED: ToolsGREEN; A48152PASS3FAIL+exactSI5targetskip, B48155PASS+same exactskip; runner log'+result['log_sha256']+'. '
        'A actual_kernel_uid_pid_and_admission_reads_zero_bytes socketTimeout; actualOMS/native engine[rejected] and foreign_real_store matching-state outcome DB_WRITE_FAILED. '
        'Native socket and inner Store causes UNKNOWN; cleanB is not cause proof or overall acceptance. Wholepre/post2066source+ZIP held. '
        'Raw summary/failures/tools/bothlegs saved .cache/continuation-20261024/linux-archives/P5-ADMIN-CURRENT-FULL-20261105/full-terminal. '
        'Next read-only exactfailure/nativefixture/Store-normalization diagnosis before new diagnostic/source lease; no unchangedfullreplay/budgetraise/assertdrop. '
        'WholeA218/B128/C447/D265/83oldasserts/journal48/sourceIRc161 and boundedpriorpasses retained. '
        'PR104/105/107 remainOPENuntil actual108verifiedmerge+allsource/WHOLEtestcontainment; CoreRuntime/kernelIO/review/merge/full5/6 OPEN.')
affected=ROOT/'.cache/continuation-20261024/linux-archives/P6-LEDGER-MAIN256A-QUALIFICATION-20261105'
xp=json.loads((affected/'P6-LEDGER-MAIN256A-AFFECTED-X86/result.json').read_text(encoding='utf-8'))
xs=json.loads((affected/'source/.cache/linux-gate/P6-LEDGER-MAIN256A-AFFECTED-X86/run-0001/summary.json').read_text(encoding='utf-8'))
assert xp['exit']==xp['acceptance_exit']==0 and xp['source_unchanged'] is True
assert xs['verdict']=='GREEN' and xs['steps']['pytest-B']['report']['outcomes']=={'passed':1443}
new=ROOT/'.cache/continuation-20261024/linux-archives/P6-LEDGER-CURRENT-FULL-R2-0A7'
condition=json.loads((new/'CONDITIONAL_GATE_READINESS.json').read_text(encoding='utf-8'))
assert condition['non_HANDOFF_2060_pins_exact'] is True
assert condition['x86_log_sha256']==xp['log_sha256']
for work in (ROOT/'.claude/worktrees/admin-read-isolation',ROOT):
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: preserve terminal admin full-gate RED without attributing cause',[
        ('- **P5 actual admin read isolation INTEGRATED CURRENT','- '+status),
        ('| P5 actual admin read isolation |','| P5 actual admin read isolation | Root01a187fc / win-naji; PR108DRAFT | '+status+' |')],
        '- ROOT بوابة الإدارة اكتملت: الساق الثانية ناجحة، والأولى فيها ثلاثة إخفاقات محفوظة؛ النتيجة الكاملة حمراء والسبب مجهول. التشخيص المحدد هو التالي، ولا قبول أو نشر نهائي.')
for work in (ROOT/'.claude/worktrees/existing-ledger-startup',ROOT):
    text=(work/'docs/HANDOFF.md').read_text(encoding='utf-8')
    replacements=[]
    for prefix in ('- **P6 existing ledger startup precondition CURRENT','| P6 existing ledger startup precondition |'):
        lines=[line for line in text.splitlines() if line.startswith(prefix)]
        assert len(lines)==1
        line=lines[0]
        assert 'x86SAME1443 pending.' in line
        line=line.replace('x86SAME1443 pending.',
             'FIRST x86SAME1443 alsoPASS'+xp['log_sha256']+'/sourceheld, strictsnapshot2061/skipped0; ARM1443held. Conditional readiness verified all2060non-HANDOFF files exact3dff and started actual unmodified fullTools+A+B on0a7/2061ZIP6722c75e. Current FULL-R2 pending actual judgment; oldff7RED and CP3causeUNKNOWN unchanged.')
        replacements.append((prefix,line))
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: qualify both ledger affected legs before current full gate',replacements,
        '- ROOT نطاق الخزنة المتأثر بالتحديث اجتاز1443 فحصًا على كل جهاز؛ بدأت البوابة الكاملة على المصدر المؤهل نفسه. السبب القديم لإخفاق إعادة التشغيل غير محسوم والبوابة القديمة باقية حمراء؛ لا إغلاق للمرحلة٦ بعد.')
