"""Root-authorized DisableW terminal records only. Never modifies product source."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
P=H/'composed-source9-current-pregate-v1'
S=H/'composed-source9-first3-preparation-v1'
LABEL='DIAG-P6-DISABLE-COMPOSED3-A'
HEAD='40c2c7a9603bd53464fc326a04c95eb7ef75c19b'
TREE='c4929b8191bc1f2862ea25edf59299b60b1698ec'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=W,env=env,text=True).strip()
assert len(sys.argv)==2 and sys.argv[1] in {'pg','first3'}
stage=sys.argv[1]
outdir=P if stage=='pg' else S/LABEL
record_path=outdir/'TERMINAL_HANDOFF_RECORD.json'
published_path=outdir/'PUBLISHED_TERMINAL_RECORD.json'
assert outdir.is_dir() and not record_path.exists() and not published_path.exists()
assert git('branch','--show-current')=='codex/p6-portal-disable'
assert not git('status','--porcelain=v1') and not git('diff','--cached','--name-only')
expected_writable_head=HEAD if stage=='pg' else json.loads((P/'PUBLISHED_TERMINAL_RECORD.json').read_bytes())['head']
assert git('rev-parse','HEAD')==expected_writable_head
if stage=='first3': assert git('diff','--name-only',HEAD,'HEAD').splitlines()==['docs/HANDOFF.md']
cp_path=H/'disable-http-actual2-integration-author-v1/checkpoint-001-final-source9/CHECKPOINT.json'
assert sha(cp_path.read_bytes())=='daffccac065a41b641cb542c5c5bf05f2fa2ad8f0df384b50a3556f0f096cc16'
cp=json.loads(cp_path.read_bytes())
assert {p:sha((W/p).read_bytes()) for p in cp['sources']}==cp['sources']
review_path=H/'integrated-review-v1/COMPOSED_SOURCE9_REVIEW.json'
assert sha(review_path.read_bytes())=='2e75ef32d5ac52421f979f14d39297b05b7bd2b6c96c3eb10b3908cb85032c34'
pg=json.loads((P/'RESULT.json').read_bytes())
assert pg['head']==HEAD and pg['tree']==TREE and pg['physical_included_count']==pg['git_metadata_count']==2543
assert pg['included_RAW_and_all_metadata_before_after_exact']
assert json.loads((P/'BEFORE.json').read_bytes())==json.loads((P/'AFTER.json').read_bytes())
assert pg['tool_sha256']=='3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
terminal={'stage':stage,'source_head':HEAD,'source_tree':TREE,'source_count':2543,'source9':cp['sources'],
          'PG_result_sha256':sha((P/'RESULT.json').read_bytes()),'PG_result':pg,
          'not_done':'Source9 remaining139 HOLD; no wholeB/native/router/realaccounts/paid/mainPRmerge/phase acceptance',
          'old_source_bound_evidence':'healthy1fae on666; HTTP8/PG988/e521 on72c; wholeNORMAL66 f8 RED12608P2F/BSTOP unchanged. No aggregate or retag.'}
initial_sentence='دُمج هذا الاعتماد تطويريًا في فرع التعطيل، ونجح الفحص الثابت للملفات التسعة وبراهين حفظ منطقها؛ المصدر مقفول حتى مراجعةRoot وتأهيل تشغيله الجديد.'
if stage=='pg':
    good=pg['exit']==0
    status='COMPOSED_SOURCE9_PG_GREEN_FIRST3_NOTSTARTED' if good else 'COMPOSED_SOURCE9_PG_RED_STOP'
    detail=('Originalcurrent3da PG GREEN'+str(len(pg['actual_affected_paths'])) if good else 'Originalcurrent3da PG RED/STOP')
    detail+=' SHA'+sha((P/'RESULT.json').read_bytes())+' /H/composed-source9-current-pregate-v1; all2543 RAW+Git/index exactbeforeafter. '
    detail+=('Next ONLY released plain3/selectorSHA440b0192: genuineDisablehealthy1 afterchangedctor +globalarch2, original4ce/845 label'+LABEL+', AFTER thisterminalrecordpush; not139. ' if good else 'FIRST3 NOTSTARTED; Root source-onlyactualcause/claim required, no fix/rerun permission. ')
    old_sentence=initial_sentence
    sentence=('نجح فحص التهيئة الأصلي للمصدر المدمج مع ثبات الملفات٢٥٤٣؛ الحالات الثلاث المصرّح بها لم تبدأ بعد، وبقية١٣٩ معلّقة.' if good else 'أخفق فحص التهيئة الأصلي للمصدر المدمج؛ توقفت الحالات الثلاث التابعة، وبقية١٣٩ معلّقة حتى تشخيصRoot.')
else:
    assert pg['exit']==0
    actual_path=outdir/'ROOT_ACTUAL_RESULT.json'
    result=json.loads(actual_path.read_bytes())
    consumed_names=['summary.json','receipt.json','pytest-A.log','ROOT_START.json','ROOT_BEFORE.json','ROOT_AFTER.json','ROOT_OUTER_RESULT.json']
    for name in consumed_names:
        consumed=(outdir/'actual-results'/name).read_bytes()
        manifest=result['actual_artifacts'][name]
        assert len(consumed)==manifest['bytes'] and sha(consumed)==manifest['sha256']
    for name in ['START.json','BEFORE.json','AFTER.json','OUTER_RESULT.json']:
        assert (outdir/name).read_bytes()==(outdir/'actual-results'/('ROOT_'+name)).read_bytes()
    summary=json.loads((outdir/'actual-results/summary.json').read_bytes())
    step=summary['steps']['pytest-A']
    report=step['report']
    outer=json.loads((outdir/'OUTER_RESULT.json').read_bytes())
    receipt=json.loads((outdir/'actual-results/receipt.json').read_bytes())
    start=json.loads((outdir/'START.json').read_bytes())
    selectors=json.loads((S/'SELECTORS.json').read_bytes())
    assert sha((S/'SELECTORS.json').read_bytes())=='440b0192dbc7ef9ca58ac256fda024e5b670cd4f4eac756628c00f6a41a9b269'
    expected=['pytest','--leg','A','--label',LABEL,'--',*selectors]
    assert start['command']==expected and receipt['command']==['scripts/linux_gate.py',*expected]
    assert result['head']==start['head']==receipt['before']['head']==receipt['after']['head']==HEAD
    assert result['label']==start['label']==receipt['label']==LABEL
    assert result['tree']==start['tree']==TREE and result['scope']==receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
    assert result['machine']==summary['machine']=='x86_64' and result['python']==summary['python']=='3.14.8'
    assert result['exit']==receipt['exit']==step['exit']==report['exit_status']==outer['exit']
    assert result['verdict']==summary['verdict']
    assert result['outcomes']==report['outcomes'] and result['failures']==report['failures']
    assert result['skips']==report['skips'] and result['deselected']==report['deselected']
    assert result['seconds']==step['seconds']
    assert result['identity']==receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert result['included_RAW_and_all_metadata_before_after_exact']
    assert json.loads((outdir/'BEFORE.json').read_bytes())==json.loads((outdir/'AFTER.json').read_bytes())==json.loads((P/'AFTER.json').read_bytes())
    absence=json.loads((outdir/'OWNED_LABEL_ABSENCE.json').read_bytes())
    assert absence['label']==LABEL and absence['exit']==0 and absence['stdout']==absence['stderr']==''
    good=(result['exit']==0 and result['verdict']=='GREEN' and result['outcomes']=={'passed':3}
          and result['failures']==[] and result['skips']=={} and result['deselected']==0
          and report['failures']==[] and report['skips']=={} and report['skip_ids']=={}
          and report['exit_status']==0 and report['outcomes']=={'passed':3} and report['deselected']==0)
    status='COMPOSED_SOURCE9_FIRST3_ACTUALPASS_SOURCEHOLD' if good else 'COMPOSED_SOURCE9_FIRST3_ACTUALRED_STOP'
    detail=('Original4ce/845 FIRST3 ACTUAL3PASS0FAIL/CLEAN' if good else 'Original4ce/845 FIRST3 ACTUALRED/STOP')
    detail+='; ROOT'+sha(actual_path.read_bytes())+'/raw'+sha((outdir/'actual-results/pytest-A.log').read_bytes())+'/receipt'+sha((outdir/'actual-results/receipt.json').read_bytes())+'. '
    detail+='Frozen40c/Tc4929/all2543 RAW+Git/index beforeafter exact ==PG; strictda27 archive/report/receipt/originalcommands qualified and actualownedlabelabsent. '
    detail+='ONLY genuineDisablehealthy1 nowctoraffected +globalarch2 afterdependency; no139/B/other runtime. Root qualifies/release139 only after this actualresult/currentPG/newsourceinput scope review. '
    old_sentence=json.loads((P/'TERMINAL_HANDOFF_RECORD.json').read_bytes())['summary_owned_sentence']
    sentence=('نجحت الحالات الثلاث المحددة على المصدر المدمج مع الإيصال والتنظيف وثبات الملفات٢٥٤٣؛ الحالات١٣٩ لم تبدأ وتنتظر تأهيلRoot وتصريحه. نجاحاتها السابقة تبقى مرتبطة بمصادرها، ولا تغيّر إخفاق الفحص الشامل.' if good else 'أخفقت حالات من النطاق الثلاثي المحدد؛ حُفظت النتائج والتنظيف وثبات المصدر وتوقف التوسع، والحالات١٣٩ لم تبدأ.')
    terminal.update({'actual_result_sha256':sha(actual_path.read_bytes()),'actual_result':result,'summary_report':report,
                     'receipt_sha256':sha((outdir/'actual-results/receipt.json').read_bytes()),
                     'raw_sha256':sha((outdir/'actual-results/pytest-A.log').read_bytes()),
                     'owned_label_absence_sha256':sha((outdir/'OWNED_LABEL_ABSENCE.json').read_bytes()),
                     'original_command_scope':expected})
terminal.update({'status':status,'summary_owned_sentence':sentence})
path=W/'docs/HANDOFF.md'
before=path.read_bytes()
content=before.decode('utf-8')
lines=content.splitlines()
nows=[s for s in lines if ' TO ROOT / CODEX-P5: PORTALDISABLE7 ' in s]
rows=[s for s in lines if s.startswith('| P6 paired provider disable consumer |')]
assert len(nows)==len(rows)==1 and content.count(old_sentence)==1
shared=('Source9 CPdaff/static9PASS949/independent composedC0_SOURCE_ONLY2e75 held; init0e1/app7af/Core835/Securityeb0/fixtureafb/Disabletestc5a/scope7fe/trip505/testapp12e. '
        'HF/AGENTS integration docs retained; source9HOLD/records-only lease, no product edits. '
        'Old139/44fn literalAST is DATA/HOLD not passed or autorun; no oldhealthyfae666/HTTP98872c receipt retag/aggregate. '
        'OriginalwholeNORMAL66 f8 RED12608P2F/CLEAN/BNEVERSTARTED staysRED. '
        'No nativeUID1001/1002/1003/pristineclosure/router acceptance from DATA; realaccountsBLOCKEDP7P8/no paidLIVE. '
        'Root furtherinput/selector/currentPG/runtime authorization/phaseIR/wholegates/verifiedmerge/release/deploy/full6 OPEN.')
now='ANSWER '+datetime.now(timezone.utc).isoformat()+' TO ROOT / CODEX-P5: PORTALDISABLE7 '+status+'; SBox/win-naji ownDisableW RECORDS_ONLY Git/index/HF. '+detail+shared
row='| P6 paired provider disable consumer | Root01a1d35d-6f16 / SBox records-only PG+FIRST3 / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | '+status+'; '+detail+shared+' |'
content=content.replace(nows[0],now,1).replace(rows[0],row,1).replace(old_sentence,sentence,1)
assert path.read_bytes()==before and {p:sha((W/p).read_bytes()) for p in cp['sources']}==cp['sources']
path.write_bytes(content.encode('utf-8'))
terminal.update({'HF_before_sha256':sha(before),'HF_after_sha256':sha(path.read_bytes()),'utc':datetime.now(timezone.utc).isoformat()})
record_path.write_text(json.dumps(terminal,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert git('diff','--name-only').splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=W,env=env,check=True)
assert git('diff','--cached','--name-only').splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record composed disable '+stage+' terminal result'],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD')
assert git('diff','--name-only',HEAD,head).splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','push','origin','HEAD:refs/heads/codex/p6-portal-disable'],cwd=W,env=env,check=True)
remote=git('ls-remote','origin','refs/heads/codex/p6-portal-disable').split()[0]
assert remote==head and not git('status','--porcelain=v1')
publication={'head':head,'tree':git('rev-parse','HEAD^{tree}'),'count':2543,'remote_head':remote,'clean':True,
             'source_head':HEAD,'only_doccarrier_delta':['docs/HANDOFF.md'],'stage':stage,'status':status,
             'terminal_record_sha256':sha(record_path.read_bytes()),'good':good}
published_path.write_text(json.dumps(publication,indent=2)+'\n',encoding='utf-8')
print(json.dumps(publication,indent=2))
