from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; base=root/'.cache/p6-full-closure/installed-projection-v1/ir11-ir12-test-first/native-baseline'
ir11=json.loads((base/'P6-IR11-SLOT-BASELINE-c82-result.json').read_text(encoding='utf-8')); assert not ir11['qualified'] and ir11['summary']['steps']['pytest-B']['report']['outcomes']=={'failed':8,'passed':10}
ir12=json.loads((base/'P6-IR12-CRASH-BASELINE-c82/result.json').read_text(encoding='utf-8')); assert ir12['causal_proof_qualified'] and ir12['qualified'] is False and ir12['exit']==1 and len(ir12['reports'])==6
e=root/'.cache/p6-full-closure/installed-projection-v1/ir11-production-repair'; e.mkdir()
note='Actual c829/1945/ZIP9ce1 IR11 B8FAIL10PASS/raw39d276c1; exactCore+IMAGEvalidslot refusal and65length wrongacceptance proven. IR12 realRoot6controls actual2recoverFAIL+4guardPASS/raw941ee5ca, all genuinekilledPID SIGKILL9, target+temp sameinode nlink2 and distinctrestartheld captured; stateRED_WITH_QUALIFIED_CAUSAL_PROOF, not GREEN. ROOT claims minimal IR11 Core/SupervisorImage slot grammar64 fix, preserving program _RELEASE_VERSION at587. ROOT releases helper productionONLY brain_startup_coordinator.py +brain_runtime_policy.py for IR12 atomic initial no-replace publish or exactownedaliasrecovery; preserve different/unsafeexistingentry, namespace/custody checks, unknownalias/corrupt HELD, no externaldeletion. Tests allunchanged; no newsource beyondthese2. Actualbaseline6source held, authoritativereadyfalse. Other owners repairIR09charter andIR10control from109P3Factual proof.'
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' '+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: ثبتت فجوة أسماء الإصدار في8حالات فاشلة و10ناجحة، وثبتت فجوة النشر بقتل عمليتين فعليًا مع نجاح4حواجز للبيانات غير الآمنة. حُفظت الإخفاقات وأُطلق إصلاح الإنتاج؛ لا قبول كامل بعد.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): record actual slot and crash failures and release precise repairs'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
core=repo/'src/trader/sys/service/brain_installation.py'; raw=core.read_bytes(); assert hashlib.sha256(raw).hexdigest()=='6483b493e47c64b3768a14cfa055434117bb448c69b1b3a5735fe3b86e5bcf88'; (e/'brain_installation-before.py').write_bytes(raw)
old=raw.decode('utf-8'); needle='_VERSION: Final = re.compile(r"[0-9][A-Za-z0-9.!+_]{0,99}")'; assert old.count(needle)==1
new=old.replace(needle,'_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")',1)
a=ast.parse(old); b=ast.parse(new)
for n in ast.walk(a):
 if isinstance(n,ast.Constant) and n.value=='[0-9][A-Za-z0-9.!+_]{0,99}': n.value='[A-Za-z0-9][A-Za-z0-9_.-]{0,63}'
assert ast.dump(a)==ast.dump(b)
core.write_text(new,encoding='utf-8',newline='\n')
image=repo/'deploy/router/supervisor_image.py'; raw=image.read_bytes(); assert hashlib.sha256(raw).hexdigest()=='11d6625f01bfea1435bea6b82055d4c8bf74ca38f7271d5b2d4609e9e715b54c'; (e/'supervisor_image-before.py').write_bytes(raw)
old=raw.decode('utf-8'); needle='_RELEASE_VERSION: Final = re.compile(r"[0-9][A-Za-z0-9.!+_]{0,99}")'; assert old.count(needle)==1
new=old.replace(needle,needle+'\n_SAFEBOX_SLOT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")',1); assert new.count('_RELEASE_VERSION.fullmatch(self.sv)')==1; new=new.replace('_RELEASE_VERSION.fullmatch(self.sv)','_SAFEBOX_SLOT.fullmatch(self.sv)',1)
a=ast.parse(old); b=ast.parse(new); newconst=next(n for n in b.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_SAFEBOX_SLOT'); b.body.remove(newconst)
for n in ast.walk(b):
 if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='_SAFEBOX_SLOT': n.value.id='_RELEASE_VERSION'
assert ast.dump(a)==ast.dump(b)
image.write_text(new,encoding='utf-8',newline='\n')
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 d=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(core),str(image)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':d.returncode,'stdout':d.stdout,'stderr':d.stderr}); (e/'static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert d.returncode==0,(d.stdout,d.stderr)
pins={p.relative_to(repo).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (core,image)}
lines=h.read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel IMAGE installed-provider projection |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+' IR11 minimal source repair now adopted '+json.dumps(pins,sort_keys=True)+'; all otherAST/programversion rules held, all tests byteexact. Native repair18UNRUN next. |' if prefix.startswith('|') else lines[i]+' IR11 minimal source repair adopted '+json.dumps(pins,sort_keys=True)+'; all otherAST/programversion rules held/tests byteexact. Native18repairUNRUN.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(e/'repair-proof.json').write_text(json.dumps({'source':pins,'Core_only_slot_regex_literal_changed':True,'IMAGE_only_separate_slot_constant_and_sv_reference_changed':True,'program_version_rule_unchanged':True,'tests_unchanged':True,'original_baseline_raw_sha256':ir11['log_sha256'],'native_repair_status':'UNRUN'},indent=2)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add',core.relative_to(repo).as_posix(),image.relative_to(repo).as_posix(),'docs/HANDOFF.md'],['git','commit','-m','fix(p6): accept exactly the signed loader slot grammar across Core and IMAGE'],['git','push','origin','claude/p6-attestd-runkinds']): subprocess.run(a,cwd=repo,check=True)
