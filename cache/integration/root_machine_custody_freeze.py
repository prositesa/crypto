from pathlib import Path
from datetime import UTC,datetime
import ast,copy,hashlib,json,subprocess,sys,traceback
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-machine-custody';BASE='4f19a2788f41c5692c4875a6835c607d98a1ad40'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/machine-custody-v1'
def failhook(kind,error,tb):
 with (Q/'PREPARATION_FAILURES.log').open('a',encoding='utf-8') as f:f.write(''.join(traceback.format_exception(kind,error,tb)))
 sys.__excepthook__(kind,error,tb)
sys.excepthook=failhook
files=['src/trader/risk/native_paper.py','src/trader/sys/service/paper_order_records.py','tests/unit/service/test_native_paper_machine_custody.py']
def run(*args):
 p=subprocess.run(args,cwd=W,capture_output=True,text=True,encoding='utf-8')
 if p.returncode:
  with (Q/'PREPARATION_FAILURES.log').open('a',encoding='utf-8') as f:f.write(repr(args)+'\n'+p.stdout+p.stderr+'\n')
  p.check_returncode()
 return p.stdout
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
logs=[]
for args in [('ruff','check',*files),('ruff','format','--check',*files),('mypy','--strict',*files)]:logs.append(run(str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m',*args))
(Q/'STATIC3.log').write_text('\n'.join(logs),encoding='utf-8',newline='\n')
class Inverse(ast.NodeTransformer):
 def visit_AnnAssign(self,n):
  if isinstance(n.target,ast.Name) and n.target.id=='_NATIVE_PAPER_MACHINE_INSTALLATIONS':return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if any(isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id=='_NATIVE_PAPER_MACHINE_INSTALLATIONS' for t in n.targets):return None
  if any(isinstance(t,ast.Name) and t.id=='_NATIVE_PAPER_READ_ORIGINALS' for t in n.targets):
   c=n.value.args[0].generators[0];assert isinstance(c.iter,ast.Tuple);assert [x.value for x in c.iter.elts][-2:]==['__init__','_account_physical'];c.iter.elts=c.iter.elts[:-2]
  return self.generic_visit(n)
 def visit_If(self,n):
  if isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Call) and isinstance(n.test.comparators[0],ast.Tuple):
   right=n.test.comparators[0]
   if [getattr(x,'value',None) for x in right.elts]==['read','capture_source_async','_capture_root','__init__','_account_physical']:right.elts=right.elts[:-2]
  return self.generic_visit(n)
 def visit_FunctionDef(self,n):
  if n.name=='__init__' and any(isinstance(x,ast.Assign) and any(isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id=='_NATIVE_PAPER_MACHINE_INSTALLATIONS' for t in x.targets) for x in ast.walk(n)):
   assert isinstance(n.body[-2],ast.Assign) and isinstance(n.body[-1],ast.If);n.body=n.body[:-2]
  if n.name=='machine_snapshot':
   for x in n.body:
    if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id=='value':x.value=ast.Attribute(value=ast.Name(id='self',ctx=ast.Load()),attr='_machine_snapshot',ctx=ast.Load())
   assert isinstance(n.body[-3],ast.Assign) and n.body[-3].targets[0].id=='installed';n.body=n.body[:-3]+n.body[-1:]
  if n.name=='_complete_native_paper_journal_issuer':
   for x in ast.walk(n):
    if isinstance(x,ast.For) and isinstance(x.iter,ast.Tuple) and any(isinstance(y,ast.Constant) and y.value=='_snapshot' for y in x.iter.elts):x.iter.elts=[y for y in x.iter.elts if y.value!='_snapshot']
  return self.generic_visit(n)
old=ast.parse(run('git','show',f'{BASE}:{files[0]}'));new=ast.parse((W/files[0]).read_text(encoding='utf-8'));inv=Inverse().visit(copy.deepcopy(new));assert ast.dump(inv)==ast.dump(old),'native whole-module inverse'
oldservice=ast.parse(run('git','show',f'{BASE}:{files[1]}'));service=ast.parse((W/files[1]).read_text(encoding='utf-8'))
for n in service.body:
 if isinstance(n,ast.ImportFrom) and n.module=='trader.risk.native_paper':n.names=[a for a in n.names if a.name not in ('_JOURNAL_ISSUER_CHECK','_JOURNAL_ISSUER_CLASS','_journal_issuer_definition')]
 if isinstance(n,ast.ClassDef) and n.name=='NativePaperOrderRecords':
  for fn in n.body:
   if isinstance(fn,ast.FunctionDef) and fn.name in ('load_keys','record','order','dispatch_state'):
    assert isinstance(fn.body[0],ast.Expr) and fn.body[0].value.func.id=='_journal_issuer_definition';assert isinstance(fn.body[1],ast.If);assert fn.body[2].value.func.id=='_JOURNAL_ISSUER_CHECK';fn.body=fn.body[3:]
assert ast.dump(service)==ast.dump(oldservice),'actor whole-module inverse'
test=ast.parse((W/files[2]).read_text(encoding='utf-8'));names=[n.name for n in test.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')];assert len(names)==1
for n in ast.walk(test):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':assert n.args[0].value!='request'
changed=run('git','diff','--name-only',BASE).splitlines();assert set(changed)<=set(files+['docs/HANDOFF.md','AGENTS.md']),changed
proof={'grade':'SOURCE_STATIC_ONLY_NATIVE_UNRUN','base':BASE,'source_sha256':{f:sha(W/f) for f in files},'whole_native_module_inverse_exact':True,'whole_actor_module_inverse_exact':True,'scope':'Only four already-validated restore/READ/FULL sites install private weak owner->PURE6machine witness. Actualgetter class/backend/source first then identity/members, original financial algorithms/row/SQL/CAS/horizon/Task/currentRoot unchanged. Finite2producerCode pins and existing canonical issuer role census+4 sync prechecks, no new framework.','statics':'Ruff/format/mypy3GREEN','static_log_sha256':sha(Q/'STATIC3.log'),'native_selectors':[files[2]+'::'+names[0]+'['+n+']' for n in ('__init__','_account_physical')],'negative_scenario':'UID actualnonemptySENT copied/empty/inplace/helper/foreignissuer cofactor separately authored before this native; source proof/currentunion still owed.','remaining':'SAME E11 source remedy review/currentPG/native, original14 and genuine controlledchain allUNRUN, no default/fullphase credit.'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
h=W/'docs/HANDOFF.md';oldh=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC');line=f'ANSWER {stamp} TO E11/UID/CLAUDE/ROOT: SAME machine census custody remedy source/static3GREEN, SOURCE_PROOF SHA{sha(Q/"SOURCE_PROOF.json")}, complete native+actor whole-module inverses exact4f19 after onlydeclared changes. Weak actualowner witness pure6fields survivesretire; four actual Storevalidated installs only, no directreceiver mirror/SQL. Added finite original __init__/_account_physical Code/globals, existing canonical issuer qualifies_snapshot BEFORE all4sync getter calls with no foreigncheckgetter. Root newproducerCode2 controls UNRUN; UID realSENT copy/empty/inplace/helper/foreigncapsule controls separate. FinalcurrentPG/SAMEreview next; actor14/native/fullphaseOPEN.'
newh=oldh.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
board=newh.index('## Work board (claim before you start; one line per task; open tasks only)');at=newh.index('|---|---|---|',board)+len('|---|---|---|');newh=newh[:at]+'\n| P5 native machine installed checkpoint custody | Root01a187fc / win-naji | SOURCE/static3GREEN, whole2product inverses qualified; exact4actual installs/privateweak witness +canonical snapshot census precheck. New2producer controlsUNRUN/UIDrealSENTnegativesseparate/currentPG/SAMEreview/native/default/fullgoalOPEN. |'+newh[at:]
assert h.read_text(encoding='utf-8')==oldh;h.write_text(newh,encoding='utf-8',newline='\n')
a=W/'AGENTS.md';s=a.read_text(encoding='utf-8');a.write_text(s+'\n- Installed machine DATA must retain its actual producer installation witness beyond READ/FULL work retirement. Type plus an unchanged financial digest cannot prove a complete pending-order census: TX2 can leave that digest unchanged. Detect copied/emptied checkpoints and replaced tuple members; qualify each introduced snapshot helper through the existing canonical defining-role check before a synchronous getter calls it, including foreign issuer exports before attribute lookup. Keep witnesses independent of donated receiver fields and free of owner/Task back-reference cycles.\n',encoding='utf-8',newline='\n')
run('git','add',*files,'docs/HANDOFF.md','AGENTS.md');print(run('git','commit','-m','Bind native PAPER recovery census to actual installed machine custody'));print(run('git','push','origin','HEAD'));print(json.dumps(proof))
