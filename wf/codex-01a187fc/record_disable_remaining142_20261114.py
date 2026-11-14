"""Records-only dispatch/terminal for the released composed-source142 diagnostic."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import math
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
P=H/'composed-source9-current-pregate-v1'
N=H/'composed-source9-remaining-preparation-v1'
LABEL='DIAG-P6-DISABLE-REMAINING142-A'
HEAD='40c2c7a9603bd53464fc326a04c95eb7ef75c19b'
TREE='c4929b8191bc1f2862ea25edf59299b60b1698ec'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
git=lambda *args:subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,text=True).strip()
encode=lambda value:(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
assert len(sys.argv)==2 and sys.argv[1] in {'dispatch','terminal'}
stage=sys.argv[1]
outdir=N if stage=='dispatch' else N/LABEL
record_path=outdir/('DISPATCH_RECORD.json' if stage=='dispatch' else 'TERMINAL_HANDOFF_RECORD.json')
published_path=outdir/('PUBLISHED_DISPATCH_RECORD.json' if stage=='dispatch' else 'PUBLISHED_TERMINAL_RECORD.json')
assert outdir.is_dir() and not record_path.exists() and not published_path.exists()
if stage=='dispatch': assert not(N/LABEL).exists()
expected_head='0456246ae7a2c0f64123f5559e3aa4b10fab09bb' if stage=='dispatch' else json.loads((N/'PUBLISHED_DISPATCH_RECORD.json').read_bytes())['head']
assert git('rev-parse','HEAD')==expected_head and git('branch','--show-current')=='codex/p6-portal-disable'
assert not git('status','--porcelain=v1') and not git('diff','--cached','--name-only')
assert git('diff','--name-only',HEAD,'HEAD').splitlines()==['docs/HANDOFF.md']
q_path=N/'QUALIFICATION.json'
assert sha(q_path.read_bytes())=='f8645684461559213eac8dd6cf4f6f31332a8585dd3b5455d874fc0cb496b46d'
q=json.loads(q_path.read_bytes())
selector_path=N/'COMBINED142_SELECTORS.json'
assert sha(selector_path.read_bytes())=='4d5c6bda73812fbaebd14e41d6767c3f7836564811a6db026903299f0e115047'
selectors=json.loads(selector_path.read_bytes())
assert isinstance(selectors,list) and all(isinstance(s,str) for s in selectors) and len(selectors)==len(set(selectors))==46
assert not(set(selectors)&set(q['membership']['excluded_current3']))
sources=q['before']['source9']
assert {p:sha((W/p).read_bytes()) for p in sources}==sources
assert {p:sha((R/p).read_bytes()) for p in q['before']['tool_pins']}==q['before']['tool_pins']
assert {p:sha((R/p).read_bytes()) for p in q['before']['canonical_plan_pins']}==q['before']['canonical_plan_pins']
case_counts={}
trees={}
for selector in selectors:
    path,name=selector.split('::')
    assert '[' not in selector
    if path not in trees: trees[path]=ast.parse((W/path).read_text(encoding='utf-8'))
    found=[n for n in trees[path].body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(found)==1
    node=found[0]
    assert sha(ast.dump(node,include_attributes=False).encode('utf-8'))==q['per_selector_AST_literal_parameter_membership'][selector]['function_AST_sha256']
    rows=[]
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            names=ast.literal_eval(d.args[0]); names=names.split(',') if isinstance(names,str) else names
            assert 'request' not in [n.strip() for n in names]
            assert isinstance(d.args[1],(ast.List,ast.Tuple))
            rows.append(len(d.args[1].elts))
    case_counts[selector]=math.prod(rows)
    assert case_counts[selector]==q['per_selector_AST_literal_parameter_membership'][selector]['literal_cases']
assert sum(case_counts.values())==142
pg=json.loads((P/'RESULT.json').read_bytes())
assert sha((P/'RESULT.json').read_bytes())=='f74e9ca06da0388eef75ab1f91bf03b72ef3cf60b1187cf8f725d1621cac2b9a'
assert pg['head']==HEAD and pg['tree']==TREE and pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['physical_included_count']==pg['git_metadata_count']==2543
current3_path=H/'composed-source9-first3-preparation-v1/DIAG-P6-DISABLE-COMPOSED3-A/ROOT_ACTUAL_RESULT.json'
assert sha(current3_path.read_bytes())=='75a09ebc4e756ad349f2e5be46c7dba2ed44e05eed9c39ae5bc7b66eb52aeb15'
current3=json.loads(current3_path.read_bytes())
assert current3['head']==HEAD and current3['outcomes']=={'passed':3} and current3['exit']==0
terminal={'stage':stage,'source_head':HEAD,'source_tree':TREE,'source_count':2543,'source9':sources,
          'qualification_sha256':sha(q_path.read_bytes()),'selectors_sha256':sha(selector_path.read_bytes()),
          'plain_functions':46,'literal_cases':142,'per_selector_literal_counts':case_counts,
          'PG_sha256':sha((P/'RESULT.json').read_bytes()),'current_first3_ROOT_sha256':sha(current3_path.read_bytes()),
          'old_evidence':'fae original666 /988 original72c /wholeNORMAL66 f8 RED12608P2F BSTOP retained; no retag or synthetic3+142 receipt',
          'source9_HOLD':True,'no_more_scope':'No currenthealthy/global2 repeats, other scope/B/native/router/realaccounts/paid/mainPRmerge/fullphase acceptance'}
previous3=json.loads((current3_path.parent/'TERMINAL_HANDOFF_RECORD.json').read_bytes())
if stage=='dispatch':
    status='COMPOSED142_RELEASED_PRELAUNCH_SOURCEHOLD'
    good=None
    detail=('Root released ONLY original4ce/845 LinuxDockerpytestA '+LABEL+' after currentPG67GREENf74/currentFIRST3PASS75a; '
            '46plainfn142literal cases QUALf864/combined4d5 revalidated against actual40c AST/params/noreservedrequest/currenttools/effective6. '
            '139remaining notyetexecuted on40c +3 ctor controls previouslyPASS72c nowconcretelyaffected by expanded original declaringWRITE/disablecensus; no blanket no-passed-rerun claim. '
            'Dispatchrecord before originalstart; no runtime result claimed. New unique run/ownedlabel/archive will be bound to40c/Tc4929/all2543. ')
    old_sentence=previous3['summary_owned_sentence']
    sentence='نجحت الحالات الثلاث المحددة على المصدر المدمج بإيصال مستقل؛ أُجيز الآن النطاق١٤٢ فقط:١٣٩ لم تُشغّل على هذا المصدر، وثلاثة ضوابط تهيئة تأثرت باعتمادات الدمج. لم يبدأ التشغيل بعد؛ نتائج المصادر السابقة وإخفاق الفحص الشامل باقية بهوياتها.'
else:
    result_path=outdir/'ROOT_ACTUAL_RESULT.json'
    result=json.loads(result_path.read_bytes())
    for name in ['summary.json','receipt.json','pytest-A.log','ROOT_START.json','ROOT_BEFORE.json','ROOT_AFTER.json','ROOT_OUTER_RESULT.json']:
        raw=(outdir/'actual-results'/name).read_bytes(); metadata=result['actual_artifacts'][name]
        assert sha(raw)==metadata['sha256'] and len(raw)==metadata['bytes']
    for name in ['START.json','BEFORE.json','AFTER.json','OUTER_RESULT.json']:
        assert (outdir/name).read_bytes()==(outdir/'actual-results'/('ROOT_'+name)).read_bytes()
    start=json.loads((outdir/'START.json').read_bytes())
    outer=json.loads((outdir/'OUTER_RESULT.json').read_bytes())
    summary=json.loads((outdir/'actual-results/summary.json').read_bytes()); step=summary['steps']['pytest-A']; report=step['report']
    receipt=json.loads((outdir/'actual-results/receipt.json').read_bytes())
    expected=['pytest','--leg','A','--label',LABEL,'--',*selectors]
    assert start['command']==expected and receipt['command']==['scripts/linux_gate.py',*expected]
    assert result['head']==start['head']==receipt['before']['head']==receipt['after']['head']==HEAD
    assert result['tree']==start['tree']==TREE and result['label']==start['label']==receipt['label']==LABEL
    assert result['scope']==receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
    assert result['identity']==receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert result['machine']==summary['machine']=='x86_64' and result['python']==summary['python']=='3.14.8'
    assert result['exit']==receipt['exit']==step['exit']==report['exit_status']==outer['exit']
    assert result['verdict']==summary['verdict'] and result['outcomes']==report['outcomes']
    assert result['failures']==report['failures'] and result['skips']==report['skips'] and result['deselected']==report['deselected']
    assert result['seconds']==step['seconds'] and result['included_RAW_and_all_metadata_before_after_exact']
    assert json.loads((outdir/'BEFORE.json').read_bytes())==json.loads((outdir/'AFTER.json').read_bytes())==json.loads((P/'AFTER.json').read_bytes())
    absence=json.loads((outdir/'OWNED_LABEL_ABSENCE.json').read_bytes())
    assert absence['label']==LABEL and absence['exit']==0 and absence['stdout']==absence['stderr']==''
    good=(result['exit']==0 and result['verdict']=='GREEN' and report['outcomes']=={'passed':142}
          and report['failures']==[] and report['skips']=={} and report['skip_ids']=={} and report['deselected']==0)
    status='COMPOSED142_ACTUALPASS_SOURCEHOLD' if good else 'COMPOSED142_ACTUALRED_STOP_SOURCEHOLD'
    detail=('Original4ce/845 released142 ACTUAL142PASS0FAIL/CLEAN' if good else 'Original4ce/845 released142 ACTUALRED/STOP outcomes='+json.dumps(result['outcomes'],sort_keys=True)+'/CLEAN')
    detail+='; ROOT'+sha(result_path.read_bytes())+'/raw'+sha((outdir/'actual-results/pytest-A.log').read_bytes())+'/receipt'+sha((outdir/'actual-results/receipt.json').read_bytes())+'. '
    detail+='Frozen40c/Tc4929/all2543 RAW+Git/index beforeafter exact==currentPGf74; strictda27 inputmanifest/ownedlabel/platform/exit/verdict/receipt joins verified; actualownedlabelabsent. '
    detail+='Scope ONLY original139remaining on40c +3 ctor controls concretelydeclaring-inputaffected from72c, no currenthealthy/global2 or other scope/B repeats. '
    old_sentence=json.loads((N/'DISPATCH_RECORD.json').read_bytes())['summary_owned_sentence']
    sentence=('نجح النطاق١٤٢ المحدد على المصدر المدمج بإيصال مستقل مع التنظيف وثبات الملفات٢٥٤٣؛ تبقى نتيجة الحالات الثلاث السابقة منفصلة بهويتها، وإخفاق الفحص الشامل القديم محفوظًا. المصدر مقفول لمراجعةRoot والخطوة المؤهلة التالية.' if good else 'انتهى النطاق١٤٢ المحدد على المصدر المدمج بـ'+str(result['outcomes'].get('passed',0))+' نجاحًا و'+str(result['outcomes'].get('failed',0))+' إخفاقات؛ حُفظ التقرير والإيصال والتنظيف وثبات المصدر وتوقفت الإعادة والتوسعة حتى تشخيصRoot، دون تعديل المصدر.')
    terminal.update({'actual_ROOT_sha256':sha(result_path.read_bytes()),'actual_result':result,'summary_report':report,
                     'raw_sha256':sha((outdir/'actual-results/pytest-A.log').read_bytes()),'receipt_sha256':sha((outdir/'actual-results/receipt.json').read_bytes()),
                     'owned_label_absence_sha256':sha((outdir/'OWNED_LABEL_ABSENCE.json').read_bytes()),'original_command_scope':expected})
terminal.update({'status':status,'summary_owned_sentence':sentence})
path=W/'docs/HANDOFF.md'; before=path.read_bytes(); content=before.decode('utf-8'); lines=content.splitlines()
nows=[s for s in lines if ' TO ROOT / CODEX-P5: PORTALDISABLE7 ' in s]
rows=[s for s in lines if s.startswith('| P6 paired provider disable consumer |')]
assert len(nows)==len(rows)==1 and content.count(old_sentence)==1
shared=('Source9CPdaff/static9PASS949/independentC0_SOURCE_ONLY2e75 held; records-only lease/source9HOLD/no source edits. '
        'CurrentFIRST3 ROOT75a bound40c preserved SEPARATELY, no fresh145 or invented combinedreceipt/positiveIDlogs. '
        'Oldfae666/HTTP98872c/originalwholeNORMAL66 f8 RED12608P2F/CLEAN/BSTOP remainoriginalHEADs. '
        'No nativeUID1001/1002/1003/pristineclosure/router acceptance from DATA; realaccountsBLOCKEDP7P8/no paidLIVE. '
        'Root nextqualification/phaseIR/wholegates/verifiedmerge/release/deploy/full6 OPEN; no mainPRmerge/native/Rootroles/extra scope.')
now='ANSWER '+datetime.now(timezone.utc).isoformat()+' TO ROOT / CODEX-P5: PORTALDISABLE7 '+status+'; SBox/win-naji ownDisableW RECORDS_ONLY Git/index/HF. '+detail+shared
row='| P6 paired provider disable consumer | Root01a1d35d-6f16 / SBox records-only combined142 / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | '+status+'; '+detail+shared+' |'
content=content.replace(nows[0],now,1).replace(rows[0],row,1).replace(old_sentence,sentence,1)
assert path.read_bytes()==before and {p:sha((W/p).read_bytes()) for p in sources}==sources
path.write_bytes(content.encode('utf-8'))
terminal.update({'HF_before_sha256':sha(before),'HF_after_sha256':sha(path.read_bytes()),'utc':datetime.now(timezone.utc).isoformat()})
record_path.write_bytes(encode(terminal))
assert git('diff','--name-only').splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=W,env=env,check=True)
assert git('diff','--cached','--name-only').splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record composed disable142 '+stage],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD'); tree=git('rev-parse','HEAD^{tree}')
assert git('diff','--name-only',HEAD,head).splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','push','origin','HEAD:refs/heads/codex/p6-portal-disable'],cwd=W,env=env,check=True)
remote=git('ls-remote','origin','refs/heads/codex/p6-portal-disable').split()[0]
assert remote==head and not git('status','--porcelain=v1')
published={'head':head,'tree':tree,'count':2543,'remote_head':remote,'clean':True,'source_head':HEAD,
           'only_doccarrier_delta':['docs/HANDOFF.md'],'stage':stage,'status':status,'good':good,
           'record_sha256':sha(record_path.read_bytes())}
published_path.write_bytes(encode(published))
print(json.dumps(published,indent=2))
