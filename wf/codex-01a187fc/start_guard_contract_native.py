from pathlib import Path
import ast
import datetime
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); base='3271adaf567556d217bd6ab241cda1e857411226'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/pre-p4-quality-v1/guard-triage-v1'
Q=Path('\\\\?\\'+str(Q.resolve()))
qual=json.loads((Q/'ROOT_PG_INPUT_QUALIFICATION.json').read_text(encoding='utf-8')); assert qual['source']==base
W=R/'.claude/worktrees/p5-guard-target-integration'; F=R/'.claude/worktrees/run-guard-contract-target3-native'
assert not W.exists() and not F.exists()
paths=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py']
def git(*a,cwd=R): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd)
assert not git('diff','--name-only','fcb8ab0b12a0b46f9966d09a3de8231162202b6a',base,'--',*paths)
assert not git('diff','--cached','--name-only').strip()
hf=R/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON: RootCLAIMS temporary codex/p5-guard-target-integration exact3271 plusONLYalreadyresolvedtargetcommits037ca9/ee2d; ALL3basefilesbyteexactfcb measuredbeforeport. NEW8actualLinuxprocess contracts uncollected, RootqueuesoriginalwholeNEWmodule ontest3 whilePRICEobserverOFFbaseline test2/max2. Boundedfunctional semanticmeasurement viaOFFICIAL --diagnostic, notfull175qualification/pieceREADY; no wholegate/GREENreplay. Original3271PG0independentinputqualification preserved, full175+integratedreview owed. Product9a/PRIMARY andS9source separate, no statusupgrade.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==b; hf.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Claim first native execution of bounded process contracts'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','-b','codex/p5-guard-target-integration',str(W),base],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','cherry-pick','037ca9c01','ee2d035f8'],cwd=W,check=True)
assert set(git('diff','--name-only',base,'HEAD',cwd=W).decode().splitlines())==set(paths)
for p in paths: assert git('show','HEAD:'+p,cwd=W)==git('show','77e8bccae:'+p)
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); assert hf.read_bytes()==b
hf.write_bytes(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1).encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Record explicit guard diagnostic target composition'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD'],cwd=W,check=True)
head=git('rev-parse','HEAD',cwd=W).decode().strip(); subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True)
file='tests/unit/scaffold/test_bounded_process_contracts.py'; tree=ast.parse((F/file).read_text(encoding='utf-8'))
tests=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]; assert len(tests)==6
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and ast.unparse(n.func).endswith('parametrize') and n.args:
        value=ast.literal_eval(n.args[0]); assert value!='request'
label='DIAG-GUARD-CONTRACTS-T3-ARM-A'; args=['router-pytest','--leg','A','--target','test3','--label',label,'--','-x',file]
spec=importlib.util.spec_from_file_location('_root_guard_contract_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
assert gate._router_job_of(gate._parser().parse_args(args))==gate.RouterJob('pytest','A',('-x',file),target='test3')
assert not git('status','--porcelain',cwd=F)
out=Q/'NATIVE_CONTRACT_PREFLIGHT.json'; assert not out.exists(); out.write_text(json.dumps({'head':head,'source_base':base,'worktree':str(F),'only3toolports_andHF_differ':True,'whole_new_module_six_functions_eight_cases_AST':True,'source_PG_independent_static_qualification':True,'scope':'DIAGNOSTIC_NOT_QUALIFYING','full175_qualification':'UNRUN','command':args},indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON: STARTONLY {label} firstactualwholeNEW8process-contractcases/test3 literalroot@172.31.0.5/trader-test3/22, OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}, source3271 product/helper/testsheld except3explicitclosedtargetports+HF. Originalsharedhelper defaultUTF8/seedcaller held; bytes/passFD/stdin/UID/GID/groups/umask/check+realpipeholdinggrandchild areactualKerneloperations, no rolemock/grant. Static/wholemoduleASTselectors/requiredCLIpreflight done; OFFICIAL --diagnostic NOTqualifying/full175+reviewowed, no partialphaseacceptance. OneotherPRICEbaseline test2/max2, .3retirementheld.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==b; hf.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Start original new process contract module on native target'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
