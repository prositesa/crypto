from pathlib import Path
import hashlib
import json
import runpy
import shutil

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/admin-read-isolation'
ARCH=ROOT/'.cache/continuation-20261024/linux-archives/P5-ADMIN-CURRENT-FULL-20261105'
RAW=ARCH/'source/.cache/linux-gate/P5-ADMIN-CURRENT-FULL-20261105/run-0001'
text=(RAW/'pytest-A.log').read_text(encoding='utf-8')
reports=[json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in text.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(reports)==1
report=reports[0];test=report['steps']['pytest-A']['report']
assert test['outcomes']=={'failed':3,'passed':48152,'skipped':1}
manifest=json.loads((ARCH/'manifest.json').read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(ARCH/'source.zip')==manifest['archive_sha256']
assert all(sha(ARCH/'source'/n)==d for n,d in manifest['files'].items())
out=ARCH/'partial-leg-A';out.mkdir()
shutil.copy2(RAW/'pytest-A.log',out/'pytest-A.log')
result={'head':manifest['head'],'archive_sha256':manifest['archive_sha256'],'source_files':len(manifest['files']),
 'leg':'A','status':'TERMINAL_RED_LEG_ONLY; B and whole adjudicator still running','report':report,'log_sha256':sha(RAW/'pytest-A.log'),
 'all_frozen_source_archive_pins_held_at_record':True,'whole_before_after_qualification':'pending outer runner terminal; do not invent',
 'classification':'Three actual failures, cause unresolved; no Admin/source/environment attribution. Preserve all focused/source review evidence bounded only.',
 'next':'Wait B actual terminal; inspect exact failed scope/native socket and normalized Store context before any new diagnostic/source lease or full replay'}
(out/'PARTIAL_A_TERMINAL.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
status=('**P5 actual admin read isolation INTEGRATED CURRENT (Root01a187fc / win-naji; PR108DRAFT):** '
 'Current source b44e8a8dd /2066ZIP44cf5121, all14 source/test pins exactc161; actualmainPR110/111 inputs qualified5ca6 and affected11architecture PASS EACH5397/dba2. '
 'FULL current gate now has actual terminal legA RED3:48152PASS3FAIL+exactSI5target-onlyskip, log'+result['log_sha256']+'. '
 'Failed actual_kernel_uid_pid_and_admission_reads_zero_bytes (socket TimeoutError), engine actualOMS/native publication [rejected] (DB_WRITE_FAILED), foreign_real_store matching-state outcome (DB_WRITE_FAILED). '
 'Inner Store causes and native socket timeout cause unresolved; no Admin/source/environment attribution. All frozen2066+ZIP pins checkedheld now; wholepre/post/strictjudge stillpending B. '
 'B stillRUNNING, no terminal whole judgment/GREEN. Evidence .cache/continuation-20261024/linux-archives/P5-ADMIN-CURRENT-FULL-20261105/partial-leg-A. '
 'Do not restart unchangedfullgate or loosenlimits/assertions; waitB then exactfailedscope diagnosis underowner. '
 'WholeA218/B128/C447/D265/83oldasserts/journal48 and prior sourceIRc161/boundedpasses retainedonlytheirscope. '
 'PR104/105/107 remainOPENuntilactual108verifiedmerge+allsource/testscontainment; actualCoreRuntime/kernelIO/full5/6 OPEN.')
for work in (WORK,ROOT):
    update(work,checked(work,'git','rev-parse','HEAD'),'docs: preserve admin full-gate leg A failures while leg B continues',[
      ('- **P5 actual admin read isolation INTEGRATED CURRENT','- '+status),
      ('| P5 actual admin read isolation |','| P5 actual admin read isolation | Root01a187fc / win-naji; PR108DRAFT | '+status+' |')],
      '- ROOT بوابة الإدارة: انتهت الساق الأولى بثلاثة إخفاقات محفوظة، والساق الثانية مستمرة. الأسباب لم تُحسم؛ لا نجاح كامل أو إعادة تشغيل للبوابة بلا تشخيص، وتبقى المرحلتان٥/٦ مفتوحتين.')
