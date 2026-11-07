from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
SOURCE='0a806e6b4b8e79d07560caed6e85b654f34699e7'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def git(work,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=work,encoding='utf-8').strip()
assert git(WORK,'rev-parse','HEAD')==SOURCE and git(WORK,'status','--porcelain')==''
result=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert result['qualified'] is True and result['after']==[] and result['own_remaining_containers']==[]
assert result['actual_report']['outcomes']=={'passed':483}
assert result['actual_report']['deselected']==0 and result['actual_report']['failures']==[] and result['actual_report']['skips']=={}
review=Q/'INDEPENDENT_INTEGRATED_SOURCE_REVIEW_E11.json'
assert sha(review)=='e5dfba0e513ae5734a48340a0700a7be01a18b5437779efaa68c90d71196f9c4'
body=('DELIVERED bounded E15 five-key producer on source0a806e6b4: FIRST original frozen Linux B whole three config modules strict483 PASS/no skip/deselect/failure, '
      'full2213/ZIP7ab19a4185996a233ff34c8f7580387882af92f399d015ca2934d434a952b6a8, raw02bafb3ca654373ee0ad04c91a02d0039380a540f9b15fc3f14fb7947a9e9c07. '
      'HEAD/index/allphysical/frozen/ZIP/caller/image guards held; own container retired. Ruff/check/format+strictmypy5 GREEN. '
      'ONE seven-file nonauthor E11 review CLOSED0 e5dfba0e; original product functions unchanged, old test nodes exact except catalogue/default-coverage companions. '
      'Original MEASURED_REST_RTT, impact0, queue1.0, fault0.002, seed1 registered H/NEVER with original v1 bounds and exact export/deferred/evidence. '
      'Initial draft lint and heading-preflight failures retained and corrected before native, no rule waiver. '
      'Source lease RELEASED TO UID for ordinary SAMEPR134 integration after current owned merge; no newPR or483 replay. '
      'Evidence .cache/p6-full-closure/p5-paper-model-keys-20261107/INTEGRATION_HANDBACK.json. '
      'Actual PAPER native issuer/capital/capture/default startup, current full x86/ARM gates/review/deploy and phase acceptance remain OPEN. '
      'Sync61556/status85623 LOCK_HELD preserved, no lock break/full-sync claim.')
def update(path,branch):
    before=path.read_bytes();text=before.decode('utf-8');lines=text.splitlines(keepends=True);n=0
    for i,line in enumerate(lines):
        if line.startswith('- **P5 E15 PAPER model key producer CURRENT:**'):
            lines[i]='- **P5 E15 PAPER model key producer CURRENT:** '+body+'\n';n+=1
        elif line.startswith('| P5 E15 PAPER model key producer |'):
            lines[i]='| P5 E15 PAPER model key producer | Root author / E11 review / UID consumer / win-naji | '+body+' |\n';n+=1
    assert n==2
    text=''.join(lines)
    if branch:
        old='- ROOT سجل إعدادات PAPER الخمسة الأصلية؛ فحوص المصدر ثابتة وناجحة، وفحص Linux المحدد لم يبدأ بعد. المزامنة رفضت قفلًا مشغولًا؛ لا قبول للمراحل.'
        assert text.count(old)==1
        text=text.replace(old,'- ROOT سلّم إعدادات PAPER الخمسة الأصلية بعد نجاح483 اختبارًا من أول فحص ومراجعة مستقلة مغلقة؛ التسليم إلى UID للربط، ولا قبول كامل للمراحل.',1)
    else:
        old=next(x for x in text.splitlines() if x.startswith('- ROOT ثبّت قرار'))
        text=text.replace(old,'- ROOT ثبّت قرار التحقق قبل التنفيذ. تخطيط الأوامر65 ناجح؛ إثبات الصلاحيات الرسمي15 ناجح والتنظيف مؤكد؛ إعدادات PAPER483 ناجح ومراجعتها مغلقة وسُلّمت للربط. ربط app.py والتنفيذ والخزنة والقبول والنشر ما زال مفتوحًا؛ ٥ و٦ غير مكتملتين.',1)
    assert path.read_bytes()==before
    path.write_text(text,encoding='utf-8',newline='\n')
def commit_push(work,branch,message):
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=work,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=work,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m',message],cwd=work,check=True)
    subprocess.run(['git','push','origin',branch],cwd=work,check=True)
    head=git(work,'rev-parse','HEAD')
    assert subprocess.check_output(['git','ls-remote','origin','refs/heads/'+branch],cwd=work,text=True).split()[0]==head
    return head
update(WORK/'docs/HANDOFF.md',True)
delivered=commit_push(WORK,'codex/p5-paper-model-keys','docs: deliver E15 defaults after first whole-scope pass and independent review')
assert git(WORK,'diff','--name-only',SOURCE,delivered)=='docs/HANDOFF.md'
handback={'status':'DELIVERED_AND_RELEASED_TO_UID_FOR_ORDINARY_SAME_PR134_INTEGRATION','source_head':SOURCE,'delivery_head':delivered,
 'whole_native_scope':(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines(),'passed':483,'source_files':2213,
 'archive_sha256':'7ab19a4185996a233ff34c8f7580387882af92f399d015ca2934d434a952b6a8',
 'raw_sha256':result['raw_log_sha256'],'result_sha256':sha(Q/'RESULT.json'),'independent_review_sha256':sha(review),
 'abi':['PAPER_LATENCY_SOURCE','PAPER_IMPACT_COEFFICIENT','PAPER_QUEUE_AHEAD_FACTOR','PAPER_FAULT_RATE','PAPER_SEED','PHASE_5_PAPER_KEYS'],
 'no_passed_work_replay':True,'phase_accepted':False,'PAPER_native_issuer_or_default_runtime_accepted':False}
(Q/'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback,indent=2)+'\n',encoding='utf-8')
assert git(ROOT,'status','--porcelain')==''
update(ROOT/'docs/HANDOFF.md',False)
main=commit_push(ROOT,'main','docs: hand off E15 model keys after 483 pass and closed review')
print(json.dumps({'delivery':delivered,'main':main,'handback_sha256':sha(Q/'INTEGRATION_HANDBACK.json')}),flush=True)
