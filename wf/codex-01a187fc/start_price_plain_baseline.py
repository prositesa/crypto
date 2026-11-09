from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-price-target-integration'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/plain-native-baseline-v1'; Q.mkdir(parents=True,exist_ok=True)
def git(*a,cwd=W): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd)
base=git('rev-parse','54cc36963').decode().strip(); assert git('rev-parse','HEAD').decode().strip()==base and not git('status','--porcelain')
file='tests/unit/service/test_native_paper_contract_prices.py'; p=W/file; before=p.read_bytes(); old=before.decode('utf-8'); assert old.count('with _transport_diagnostics(watch):')==1
new=old.replace('with _transport_diagnostics(watch):','with nullcontext(watch):',1)
class Inverse(ast.NodeTransformer):
    def visit_Call(self,n):
        self.generic_visit(n)
        if isinstance(n.func,ast.Name) and n.func.id=='nullcontext' and len(n.args)==1 and isinstance(n.args[0],ast.Name) and n.args[0].id=='watch': n.func.id='_transport_diagnostics'
        return n
assert ast.dump(Inverse().visit(ast.parse(new)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
assert p.read_bytes()==before; p.write_bytes(new.encode('utf-8'))
py=str(R/'.venv/Scripts/python.exe'); env={**os.environ,'MYPYPATH':str(W/'src')}
for args in (['ruff','check','--no-cache',file],['ruff','format','--check',file],['mypy','--strict',file]):
    run=subprocess.run([py,'-I','-B','-X','utf8','-m',*args],cwd=W,env=env,capture_output=True,encoding='utf-8'); (Q/(args[0]+'_'+args[1]+'.log')).write_text(run.stdout+run.stderr,encoding='utf-8'); print(run.stdout+run.stderr); assert run.returncode==0
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON: Plain PRICE diagnostic baseline disables remaining test-only weaktransport context ONLY via nullcontext(watch); callbackcProfile alreadyOFF at54cc. ExactwholemoduleASTinverse proved; original94oracles/run_async/strictGC+warnings/product/tool/peer/data/timers/history allheld. Watch emitsUNKNOWN/no causalclaim; actualunclosed resources stillfail originalpytest. SourceSTATIC1GREEN, nextownfrozen nativefailedONE/test2 OFFICIAL --diagnostic notfullqualification/currentPG82 upgrade.\n'
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); assert hf.read_bytes()==b; hf.write_bytes(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1).encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--',file,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Measure native price path without test transport observer'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip(); F=R/'.claude/worktrees/run-price-plain-target2-native'; assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True)
name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'; tree=ast.parse((F/file).read_text(encoding='utf-8')); assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name])==1
label='DIAG-PRICE-PLAIN-T2-ARM-A'; selector=file+'::'+name; args=['router-pytest','--leg','A','--target','test2','--label',label,'--','-x',selector]
spec=importlib.util.spec_from_file_location('_root_plain_price_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
assert gate._router_job_of(gate._parser().parse_args(args))==gate.RouterJob('pytest','A',('-x',selector),target='test2')
assert not git('status','--porcelain',cwd=F)
proof={'grade':'TEST_OBSERVERS_OFF_BASELINE_ONLY_NOT_QUALIFYING','head':head,'base':base,'worktree':str(F),'only_remaining_weak_context_disabled':True,'callback_profile_already_off':True,'wholemodule_AST_inverse':True,'original_run_async_strict_warnings_GC_oracles_product_peer_timers_held':True,'static1':'GREEN','scope':'DIAGNOSTIC_NOT_QUALIFYING','command':args,'test_sha256':hashlib.sha256((F/file).read_bytes()).hexdigest()}
(Q/'FROZEN.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: STARTONLY {label} failedPRICE causalbaseline with BOTHtest-only observersOFF, OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}, test2literalroot@172.31.0.4/trader-test2/22. Onlyremainingweaktransportcontextnull substitution vs54cc, exactwholemoduleASTinverse/static1GREEN/selectoractualCLIchecked; original94oracles/run_async/strictwarnings+GC/product/tool/peer/data/history/deadlines held. Earlier54cc callback-onlyOFF stillRED/weakobserverUNKNOWN preserved; no TCPcause guessed, no libraryupgrade or warning suppression. OFFICIAL --diagnostic NOTqualifying/currentPG82notupgraded; noSourceREADY/fullphase/performance claim. GuardactualNEW8PASS+CLEAN retained/no repeat, full175+reviewopen. Native.3retirementClaudeheld/max2; acceptedPAPERorder/durable/restart/recovery/full5/6OPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==b; hf.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Start native price baseline with test observers disabled'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
