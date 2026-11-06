from pathlib import Path
import subprocess,runpy,json,hashlib,ast
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';E=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106/tools-remedy';E.mkdir(exist_ok=True)
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked'];sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert c(W,'git','rev-parse','HEAD')=='1f5be5b6b77b94aeb0dcfe52df4c94b8703fa30a';assert not c(W,'git','status','--porcelain')
prefixes=['- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT','| P6 integrated high-priority fixture regressions |'];lines=(W/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repl=[]
note=(' CURRENT Tools1f5 R2 terminalRED/log2860560553/sourceZIP-HEAD-index-imageheld, originalthreefindings retained. Root claims exact5file narrowtoolrepair: supervisor_image.py nonexecutable-source shebang rationale only; test_brain_context_startup_recovery.py formatonly; test_server_output.py definingPeerIdentityimport; test_record_v2.py literalrevision5→actual6; test_backend_profile_held.py list[str] annotation. Originalimport32/lockGREEN; dependentlegacyneverstarted. No behavior/gate/budget weakening; strictsource review andactualfailedTools required beforedependentnativelegacy. Allphaseacceptance/release remainsOPEN.')
for prefix in prefixes:
 old=next(x for x in lines if x.startswith(prefix));repl.append((prefix,old.rstrip(' |')+note+(' |' if prefix.startswith('|') else '')))
claim=h['update'](W,c(W,'git','rev-parse','HEAD'),'docs: claim the five exact current tools findings',repl,'- ROOT حفظ إخفاق أدوات تكامل٦ وحجز خمسة ملفات بعلاج محدود؛ الاختبارات التابعة لم تبدأ. تبقى صلاحيات الإنتاج وحدوده والبوابات كما هي.',True)
paths=['deploy/router/supervisor_image.py','tests/unit/service/test_brain_context_startup_recovery.py','tests/safebox/attestd/test_server_output.py','tests/unit/brain/test_record_v2.py','tests/safebox/attestd/test_backend_profile_held.py'];before={n:(W/n).read_bytes() for n in paths}
for n,b in before.items():p=E/'before'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
n=paths[0];s=before[n].decode('utf-8');needle='# Standalone IMAGE source; Docker COPY supplies executable mode for ForceCommand.';assert s.count(needle)==1
s=s.replace(needle,needle+'\n# ruff: noqa: EXE001 -- Source snapshots are 0644; Docker COPY makes trader-release 0755.')
(W/n).write_bytes(s.encode('utf-8'))
n=paths[2];s=before[n].decode('utf-8');needle='from trader_safebox.attestd.slots import SlotPool';assert s.count(needle)==1
s=s.replace(needle,'from trader_safebox.attestd.signin import PeerIdentity\n'+needle);assert s.count('server_module.PeerIdentity(')==1;s=s.replace('server_module.PeerIdentity(', 'PeerIdentity(');(W/n).write_bytes(s.encode('utf-8'))
n=paths[3];s=before[n].decode('utf-8');assert s.count('assert RECORD_READER_REVISION == 5')==1;s=s.replace('assert RECORD_READER_REVISION == 5','assert RECORD_READER_REVISION == 6');(W/n).write_bytes(s.encode('utf-8'))
n=paths[4];s=before[n].decode('utf-8');needle='    clock, table, events = SystemClock(), profiles(), []';assert s.count(needle)==1;s=s.replace(needle,'    clock, table = SystemClock(), profiles()\n    events: list[str] = []');(W/n).write_bytes(s.encode('utf-8'))
py=str(R/'.venv/Scripts/python.exe')
cmd=[py,'-I','-B','-m','ruff','format',str(W/paths[1])];r=subprocess.run(cmd,cwd=W,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.PIPE);(E/'format.stdout').write_text(r.stdout,encoding='utf-8');r.check_returncode()
assert ast.dump(ast.parse(before[paths[0]].decode('utf-8')),include_attributes=False)==ast.dump(ast.parse((W/paths[0]).read_text(encoding='utf-8')),include_attributes=False)
assert ast.dump(ast.parse(before[paths[1]].decode('utf-8')),include_attributes=False)==ast.dump(ast.parse((W/paths[1]).read_text(encoding='utf-8')),include_attributes=False)
for n in paths:
 a=ast.parse(before[n].decode('utf-8'));b=ast.parse((W/n).read_text(encoding='utf-8'));aa=[ast.dump(x,include_attributes=False) for x in ast.walk(a) if isinstance(x,ast.Assert)];bb=[ast.dump(x,include_attributes=False) for x in ast.walk(b) if isinstance(x,ast.Assert)]
 if n==paths[3]:aa=[x.replace("value=5)","value=6)") if 'RECORD_READER_REVISION' in x else x for x in aa]
 assert aa==bb,n
record={'claim':claim,'scope':paths,'before':{n:hashlib.sha256(v).hexdigest() for n,v in before.items()},'after':{n:sha(W/n) for n in paths},'source_logic_AST_exact':[paths[0],paths[1]],'all_assert_AST_exact_except_explicit_reader_revision_literal':True,'version_literal_basis':'actual current RECORD_READER_REVISION=6 after BrainStartPolicy v2 cohort; retain exact strict equality rather than loosen','source_mode_exception':'Only EXE001 at dual-use IMAGE source; Docker COPY0755 for executable trader-release and0644 stdlib copy. Official snapshots intentionally0644. No snapshot or gate changes; every other EXE rule remains enabled.'}
(E/'DELTA_PROOF.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
for name,cmd in [('ruff',[py,'-I','-B','-m','ruff','check',*paths]),('format',[py,'-I','-B','-m','ruff','format','--check',*paths]),('mypy',[py,'-I','-B','-m','mypy','--follow-imports=silent','--cache-dir',str(E/'mypy-cache'),*paths])]:
 r=subprocess.run(cmd,cwd=W,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.PIPE);(E/(name+'.stdout')).write_text(r.stdout,encoding='utf-8');(E/(name+'.stderr')).write_text(r.stderr,encoding='utf-8');print(name,r.returncode,r.stdout[-1800:],flush=True);r.check_returncode()
print('SOURCE_READY_FOR_NAUTHOR_REVIEW',json.dumps(record),flush=True)
