from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-system-target-integration'
S=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1'
Q=S/'pre-p4-quality-v1/native-target-integration-v1'; Q.mkdir(parents=True,exist_ok=True)
base='9a851567fd2be5fe2038e27aaeff842671a833cb'
toolbase='fcb8ab0b12a0b46f9966d09a3de8231162202b6a'
paths=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py']
assert not subprocess.check_output(['git','diff','--name-only',toolbase,base,'--',*paths],cwd=R)
assert not W.exists()
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).strip()
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'''ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: RootCLAIMS temporary SAMEproject codex/p5-system-target-integration fromfrozen9a, ordinaryreuse ONLYresolvedclosedtargetcommits037ca9c01/ee2d035f8. Measured ALL3tool/testbasefilesbyteexactfcb beforeapply, so no repeatedconflictresolution/metadata-ADV12dependencyimport; allcurrent9aproduct/61peer inputs held. Targettest3single3426PASS/CLEAN/runremoved accepted; Rootqueues REAL failedpreP4quality→genuineSYSTEMsetting diagnostic there WHILEactualPRICEcallbackdiagnostic runstest2, max2 total userreleased, .3remainsretirementheld. E11 static1/whole61peerHOSTDATA/sourceproof retained, oldPGguardRED122/currenttriage83 explicit/notREADY; newnative isOFFICIAL --diagnostic measurement notfullaffectedqualification, no bypass/scopeclaim. ExactselectorAST/parser/source-origin beforeeffect; nativeactualreceivedquality decides next cause, no guessedclock/data/limits changes. UIDscalarobserved+E11operatingS9+Reconactualguardrepairs parallel disjointSource ownership, nolaterphasework. FurthestacceptednativePAPER remains8d7startup/P4→FIRSTorderREFUSED, noacceptedorder/durableresult/restart/recovery/full5/6.
'''
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Claim actual PAPER diagnostic on second qualified router target'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
subprocess.run(['git','worktree','add','-b','codex/p5-system-target-integration',str(W),base],cwd=R,check=True)
subprocess.run(['git','cherry-pick','037ca9c01','ee2d035f8'],cwd=W,check=True)
changed=subprocess.check_output(['git','diff','--name-only',base,'HEAD'],cwd=W).decode().splitlines()
assert set(changed)==set(paths)
for f in paths:
    assert subprocess.check_output(['git','show','77e8bccae:'+f],cwd=R)==subprocess.check_output(['git','show','HEAD:'+f],cwd=W),f
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); t=b.decode('utf-8'); assert hf.read_bytes()==b
hf.write_bytes(t.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1).encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record explicit native diagnostic composition and retained guard RED'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
F=R/'.claude/worktrees/run-system-9a-target3-native'
assert not F.exists(); subprocess.run(['git','worktree','add','--detach',str(F),head],cwd=R,check=True)
file='tests/unit/service/test_native_paper_system_journal.py'
name='test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once'
tree=ast.parse((F/file).read_text(encoding='utf-8'))
assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name])==1
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and ast.unparse(n.func).endswith('parametrize') and n.args:
        try: value=ast.literal_eval(n.args[0])
        except (ValueError,TypeError): continue
        names=value.split(',') if isinstance(value,str) else value
        assert not isinstance(names,(tuple,list)) or 'request' not in [str(x).strip() for x in names]
label='DIAG-SYSTEM-9A-T3-ARM-A'; selector=file+'::'+name
args=['router-pytest','--leg','A','--target','test3','--label',label,'--','-x',selector]
spec=importlib.util.spec_from_file_location('_root_system_target_actual_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
job=gate._router_job_of(gate._parser().parse_args(args))
assert job==gate.RouterJob('pytest','A',('-x',selector),target='test3')
assert not subprocess.check_output(['git','status','--porcelain'],cwd=F)
proof={'grade':'EXPLICIT_DIAGNOSTIC_COMPOSITION_NOT_QUALIFYING','head':head,'source_base':base,'tool_port_commits':['037ca9c01','ee2d035f8'],'all_other_product_and_test_bytes_exact9a':True,'three_tool_files_exact77e8_reviewed':True,'worktree':str(F),'source_guard_RED':'old122/current83 retained, actual fix branch in progress, no normal READY','scope':'DIAGNOSTIC_NOT_QUALIFYING','selector_AST_and_actual_required_CLI_flags':True,'command':args}
(Q/'SOURCE_AND_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; b=p.read_bytes(); t=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
start=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: STARTONLY {label} actualgenuinepreP4quality/SYSTEMsetting pathdiagnostic onliteraltest3/root@172.31.0.5/trader-test3/22, OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}; allproduct/tests exact9a except3explicittool/testports byteexact77e8/currentcritical13nodesreviewed796b, savedSOURCE_AND_PREFLIGHT. Actualrequired --leg/closedtarget/selectorAST/reservednames checked beforedispatch. OFFICIAL --diagnostic marksNOTQUALIFYING; oldSourceguardRED122/current83 retained, no normalREADY/PG orphaseacceptance; notbypassofrefusal. ONEothernativePRICEdiagnostic ontest2, max2 userreleased, .3stillgovernedretirement. Awaitactualnativequality/setting result, do notlabelSYSTEM outcomeasPRIMARY orderACK. AcceptednativePAPERfrontier remainsolder8d7startup/P4→FIRSTorderREFUSED.\n'
t=t.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+start,1)
assert p.read_bytes()==b; p.write_bytes(t.encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Start coherent native pre-order path diagnostic on third target'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
