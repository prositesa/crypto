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
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/unprofiled-native-baseline-v1'
Q.mkdir(parents=True,exist_ok=True)
base='77e8bccae855bd635c3e5f8634ebf84e5336dcbd'
def git(*a,cwd=W): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd)
assert git('rev-parse','HEAD').decode().strip()==base and not git('status','--porcelain')
file='tests/unit/service/test_native_paper_contract_prices.py'; p=W/file; before=p.read_bytes(); old=before.decode('utf-8')
assert old.count('with _profile_loop_callbacks(capsys):')==1
new=old.replace('from contextlib import contextmanager\n','from contextlib import contextmanager, nullcontext\n',1).replace('with _profile_loop_callbacks(capsys):','with nullcontext():',1)
class Inverse(ast.NodeTransformer):
    def visit_ImportFrom(self,n):
        if n.module=='contextlib': n.names=[a for a in n.names if a.name!='nullcontext']
        return n
    def visit_Call(self,n):
        self.generic_visit(n)
        if isinstance(n.func,ast.Name) and n.func.id=='nullcontext':
            assert not n.args and not n.keywords
            n.func.id='_profile_loop_callbacks'; n.args=[ast.Name(id='capsys',ctx=ast.Load())]
        return n
assert ast.dump(Inverse().visit(ast.parse(new)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
assert p.read_bytes()==before; p.write_bytes(new.encode('utf-8'))
env={**os.environ,'MYPYPATH':str(W/'src')}; py=str(R/'.venv/Scripts/python.exe')
for args in (['ruff','check','--no-cache',file],['ruff','format','--check',file],['mypy','--strict',file]):
    run=subprocess.run([py,'-I','-B','-X','utf8','-m',*args],cwd=W,env=env,capture_output=True,encoding='utf-8')
    (Q/(args[0]+'_'+args[1]+'.log')).write_text(run.stdout+run.stderr,encoding='utf-8'); print(run.stdout+run.stderr); assert run.returncode==0
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON: PRICE test-only baseline removes solely callbackprofiler context (nullcontext); exactfullmoduleASTinverse proved, all94originaloracles/peer/data/2016history/timing/product held. Source/sharedtargettool exact77e8; SourceSTATIC1 GREEN, no normalPG/82guardRED upgrade. Next OWNdetachedclean nativefailedONE/test2 viaOFFICIAL --diagnostic toseparate actualobserveroverhead fromunchangedmarketreadiness failure; no acceptance/performance/fullphaseclaim.\n'
hf=W/'docs/HANDOFF.md'; hb=hf.read_bytes(); hs=hb.decode('utf-8'); assert hf.read_bytes()==hb
hf.write_bytes(hs.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1).encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--',file,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Measure original native price path with callback observer disabled'],cwd=W,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip(); F=R/'.claude/worktrees/run-price-unprofiled-target2-native'
assert not F.exists(); subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True)
label='DIAG-PRICE-NOPROFILE-T2-ARM-A'; name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'; selector=file+'::'+name
tree=ast.parse((F/file).read_text(encoding='utf-8')); assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name])==1
spec=importlib.util.spec_from_file_location('_root_unprofiled_price_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
args=['router-pytest','--leg','A','--target','test2','--label',label,'--','-x',selector]
assert gate._router_job_of(gate._parser().parse_args(args))==gate.RouterJob('pytest','A',('-x',selector),target='test2')
assert not git('status','--porcelain',cwd=F)
proof={'grade':'OBSERVER_OFF_BASELINE_SOURCE_ONLY_NOT_NATIVE_ACCEPTANCE','head':head,'base':base,'worktree':str(F),'one_context_AST_inverse_exact':True,'all_product_tool_peer_data_assertions_and_limits_held':True,'static_source_green':True,'scope':'DIAGNOSTIC_NOT_QUALIFYING','command':args,'test_sha256':hashlib.sha256((F/file).read_bytes()).hexdigest()}
(Q/'FROZEN.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'; hb=hf.read_bytes(); hs=hb.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: STARTONLY {label} actualfailedPRICE case observer-OFF causalbaseline onliteraltest2/root@172.31.0.4/trader-test2/22, OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}. Onewith-context substitution only/nullcontext +import; wholemoduleASTinverse/static1GREEN, original94oracles/product/tool/peer/data/history/budgets held. Priorpartial256profile RED/CLEAN/overheadunqualified preserved. OFFICIAL --diagnostic receiptNOTQUALIFYING/currentPG82 notupgraded/noSourceREADY/fullgate, no timer/policy changes. RequiredCLI/selectorAST beforeeffect passed; noothernativejob/.3test. Agentmeasured Source repeatedqualitycopies sourceproposal inreview; no copywaiver/cache/CPUfix adopted. Full5/6 acceptedorder/durableresult/restart/recovery stillOPEN.\n'
hs=hs.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==hb; hf.write_bytes(hs.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Start observer-free native price causal baseline'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
