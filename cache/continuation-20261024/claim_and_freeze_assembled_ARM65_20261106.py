from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
C=R/'.claude/worktrees/p6-arch-review-60ab'
Q=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/claude121-122-current-qualification-20261106'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
source='6215c30dee3dfced6385225d4baec10c94b953e9'
assert api['checked'](W,'git','rev-parse','HEAD')==source and not api['checked'](W,'git','status','--porcelain')
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
status=('CURRENT assembledsource6215c30dee3dfced6385225d4baec10c94b953e9: GitHubVERIFIED121MERGEDc8f306b5/122MERGED6215c30d INTO PR48reviewbranch ONLY, notmain. Actualparentsverified; fourSourcefilesexact9e951/98c21+twoSigninFILEhashes, combinedRuff/format/strictmypy4GREEN, fullsourceacceptanceOPEN. '+status)
status += ' RootCLAIMS reuseOWNcompleted detachedtestcopy .claude/worktrees/p6-arch-review-60ab forimmutable6215source; old60absource+raw51P1F fullyarchivedcanonical beforecheckout. FirstassembledARM65selection (metadata53 corrected120 +signin4whole+attest3whole+MFboundary+4architecture) Sourceexactfreeze/AST/CASrequired, current sourceidentitygapfd8f/newdependencyinputs reasonforrun, no oldstandaloneheadreplay/noexpectedwholefilecountguess. CopyHEADheldwhileofficialrunnerpending; Rootproductbranchmaycontinue. ActualtestsOnlytrader-test viaofficialrouter-pytest.'
repls=[(prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+status+' |')]
records={}
for work in [W,R]:
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: verify review-parent merges and claim exact assembled ARM gate snapshot',repls,
  '- ROOT تحقق GitHub من دمج121/122 داخل PR48 فقط، والفحص الساكن المجمع ناجح. جُهّز تثبيت المصدر6215 لفحصه الفعلي على الراوتر وإغلاق فجوة بصمة الإيصالات السابقة؛ لا دمج إلىmain أو قبول للمرحلتين بعد.',cleanup_root_summaries=True)
assert not api['checked'](C,'git','status','--porcelain')
assert api['checked'](C,'git','rev-parse','HEAD')=='60abde459d105332a07ff2518aa62757930e41db'
old=R/'.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106/router-receipts/summary.json'
assert json.loads(old.read_text(encoding='utf-8'))['router']['removed'] is True
subprocess.run(['git','checkout','--detach',source],cwd=C,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),
 str(C),'P6-ASSEMBLED-6215-ARM-20261106'],cwd=R,check=True)
A=R/'.cache/continuation-20261024/linux-archives/P6-ASSEMBLED-6215-ARM-20261106'
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'));assert m['head']==source and len(m['files'])==2309
selection=Q/'assembled-ARM-selection/ARM_LITERAL_SELECTION.txt'
assert hashlib.sha256(selection.read_bytes()).hexdigest()=='2a8eeff687cebdaa5f41484372c5c608c96866392840141a797c616b079e6e46'
nodes=selection.read_text(encoding='utf-8').splitlines();assert len(nodes)==65 and len(set(nodes))==65
for node in nodes:
 name,_,suffix=node.partition('::');syntax=ast.parse((A/'source'/name).read_text(encoding='utf-8'))
 if suffix:assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==suffix for n in syntax.body)
 for n in ast.walk(syntax):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
   arg=n.args[0]
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str):assert 'request' not in [s.strip() for s in arg.value.split(',')]
   elif isinstance(arg,(ast.Tuple,ast.List)):assert 'request' not in [s.value for s in arg.elts if isinstance(s,ast.Constant)]
record={'state':'CLAIMED_FROZEN_ACTUAL_COMMITTED_ASSEMBLED_ARM65_NOT_YET_RUN',
 'head':source,'copy':str(C),'archive_sha256':m['archive_sha256'],'files':2309,'selectors':nodes,
 'claims':records,'wholefile_case_counts':'COLLECTION_UNRUN_NO_GUESS',
 'native_replay_reason':'Previous174/112sourceidentityUNQUALIFIED +actualmetadata/package/MFinputschanged; firstqualifiedassembly',
 'phase_accepted':False}
(A/'ASSEMBLED65_PREFLIGHT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in record.items() if k!='selectors'}),flush=True)
