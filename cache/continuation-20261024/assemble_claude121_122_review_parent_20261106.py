from pathlib import Path
import copy
import hashlib
import json
import re
import runpy
import subprocess
import tomllib

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
Q=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/claude121-122-current-qualification-20261106'
T=Q/'ordinary-parent-assembly';assert not T.exists();T.mkdir()
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def git(*args):return api['checked'](W,'git',*args)
def sha(b):return hashlib.sha256(b).hexdigest()
assert not git('status','--porcelain')
assert sha((Q/'SOURCE_AND_NATIVE_INPUT_QUALIFICATION.json').read_bytes())=='fd8f60ab67f59bf1a8172e2475d90f7dee1ade7dd9f609dbad01e887bb5ffa24'
assert sha((Q/'ORDINARY_INTEGRATION_PARENT_AND_CHECK_MAP.json').read_bytes())=='ce49dd8737c715b192ec899efee4929227893e150d22060d086666897b83a1a4'
plans=[(121,'claude/p6-signin-cleanup','9e95168840b8fdb960a4097e1159d1c74e4cec2d',
 ['src/trader_safebox/attestd/signin.py','tests/safebox/attestd/test_signin.py']),
 (122,'claude/p6-attest-strict','98c21e3b20c369277825d2a550f2dd9a98148f73',
 ['src/trader_harness/supervisor/attest_result.py','tests/unit/brain/test_attest_result.py'])]
for number,branch,head,paths in plans:
 subprocess.run(['git','fetch','origin',branch],cwd=W,check=True)
 assert git('ls-remote','origin','refs/heads/'+branch).split()[0]==head
 assert set(git('diff','--name-only','defa168ffc327bd79f5fb27503e0261021c208ef',head).splitlines())==set(paths)
 for name in paths:
  assert (W/name).read_bytes()==subprocess.check_output(['git','show','defa168ffc327bd79f5fb27503e0261021c208ef:'+name],cwd=W)
records=[];allpaths=[]
for number,branch,head,paths in plans:
 parent=git('rev-parse','HEAD');assert not git('status','--porcelain')
 subprocess.run(['git','merge','--no-ff','--no-commit',head],cwd=W,check=True)
 assert git('rev-parse','MERGE_HEAD')==head
 assert set(git('diff','--cached','--name-only').splitlines())==set(paths)
 for name in paths:
  assert (W/name).read_bytes()==subprocess.check_output(['git','show',head+':'+name],cwd=W)
 changed=list(paths)
 if number==121:
  path=W/'src/trader_safebox/data/MANIFEST.toml';raw=path.read_bytes();text=raw.decode('utf-8')
  before=tomllib.loads(text);expected=copy.deepcopy(before)
  for name in paths:
   rows=[r for r in before['file'] if r['path']==name];assert len(rows)==1 and rows[0]['kind']=='FILE'
   digest=sha((W/name).read_bytes())
   wanted={'src/trader_safebox/attestd/signin.py':'b858d92202f6c8a575391fc1d91a63367a2d7de39dc71766a7b15d430be538e4',
     'tests/safebox/attestd/test_signin.py':'b97152af7c34e0fd8914db549bf42c0528de39141b80b33a47e7713d849157d2'}
   assert digest==wanted[name]
   pattern=r'(\[\[file\]\]\npath = "'+re.escape(name)+r'"\nkind = "FILE"\nsha256 = ")'+rows[0]['sha256']+r'(")'
   text,n=re.subn(pattern,lambda m:m.group(1)+digest+m.group(2),text);assert n==1
   for row in expected['file']:
    if row['path']==name:row['sha256']=digest
  assert tomllib.loads(text)==expected
  (T/'MANIFEST_BEFORE_SIGNIN.bin').write_bytes(raw);path.write_bytes(text.encode('utf-8'))
  changed.append('src/trader_safebox/data/MANIFEST.toml')
 allpaths.extend(paths)
 statics='UNRUN_INTERMEDIATE_WIP_SOURCE_ASSEMBLY'
 if number==122:
  results=[];python=R/'.venv/Scripts/python.exe'
  for cmd in [[str(python),'-I','-B','-m','ruff','check',*allpaths],
   [str(python),'-I','-B','-m','ruff','format','--check',*allpaths],
   [str(python),'-I','-B','-m','mypy','--strict','--cache-dir',str(T/'mypy-cache'),*allpaths]]:
   done=subprocess.run(cmd,cwd=W,capture_output=True)
   results.append({'command':cmd,'exit':done.returncode,'output':(done.stdout+done.stderr).decode('utf-8')})
   (T/'COMBINED_STATICS4.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
   print(json.dumps({'exit':done.returncode,'output':results[-1]['output'][:5000]}),flush=True)
   if done.returncode:raise SystemExit(done.returncode)
  statics='COMBINED_RUFF_FORMAT_STRICTMYPY4_GREEN'
 canonical=(R/'docs/HANDOFF.md').read_bytes();oldbranch=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
 prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
 status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
 status=('CURRENT THISMERGECOMMIT ordinarySOURCEassembly ofClaudePR'+str(number)+' head'+head+' into SAMEPR48reviewbranch, exactparents['+parent+','+head+']; WIPnotmain/notreadiness. '+statics+'. Native174/112 rawpasses remainSOURCEIDENTITYUNQUALIFIEDfd8f; newcommittedassembled-source gates required beforeanyreadiness/mainmerge. No blindGREENtransfer/noP0replay. '+status)
 if number==121:status += ' TwoexistingSigninFILEsha refreshed b858d922/b97152af; other295rows/kinds/PIN/INVAR/deps exact.'
 else:status += ' UnattestedattestedCallKind ABSTAIN INVALID_OUTPUT/stateNONE retained; Grok/Copilot/Kimi routingmustfallback/HELD, no fabricatedextractor.'
 replacements=[(prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
  ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+status+' |')]
 for pfx,value in replacements:
  indices=[i for i,x in enumerate(lines) if x.startswith(pfx)];assert len(indices)==1;lines[indices[0]]=value
 mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
 lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
 summary='- ROOT ضُم مصدر إصلاح كلاودي'+str(number)+' بدمج عادي داخل PR48 وتحت المراجعة فقط. المصدر المجمع سيُفحص ببصمته الفعلية؛ نجاحات174/112 السابقة محفوظة لكن ربط المصدر فيها ناقص، فلا إعلان جاهزية أو قبول للمرحلتين من هذا الدمج.'
 lines.insert(mark+2,summary);lines.insert(mark+3,'')
 (T/('HANDOFF_BEFORE_'+str(number)+'.bin')).write_bytes(oldbranch)
 assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==oldbranch
 (W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','diff','--check'],cwd=W,check=True)
 subprocess.run(['git','add',*changed,'docs/HANDOFF.md'],cwd=W,check=True)
 assert set(git('diff','--cached','--name-only').splitlines())==set(changed)|{'docs/HANDOFF.md'}
 subprocess.run(['git','commit','-m','Merge Claude PR'+str(number)+' source into P6 review assembly with acceptance debt'],cwd=W,check=True)
 merge=git('rev-parse','HEAD');assert git('rev-list','--parents','-n','1','HEAD').split()==[merge,parent,head]
 subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
 assert git('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==merge
 main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
  'docs: point to P6 PR'+str(number)+' review assembly and exact acceptance debt',
  [(pfx,value.replace('THISMERGECOMMIT',merge)) for pfx,value in replacements],summary,cleanup_root_summaries=True)
 records.append({'pr':number,'head':head,'merge_commit':merge,'parents':[parent,head],'main_pointer':main,
  'scope':'SOURCE_REVIEW_PARENT_ONLY_NOT_MAIN_ACCEPTANCE','native_source_identity_debt':True,'statics':statics})
 (T/'ORDINARY_MERGE_RECORDS.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(records[-1]),flush=True)
print(json.dumps({'final_parent_head':git('rev-parse','HEAD'),'records':records,'phase_accepted':False}),flush=True)
