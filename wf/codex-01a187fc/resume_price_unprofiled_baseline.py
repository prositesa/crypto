"""Resume only the preserved post-commit stage after a Git transport failure."""
from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-price-target-integration'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/unprofiled-native-baseline-v1'
def git(*a,cwd=W): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=cwd)
head=git('rev-parse','HEAD').decode().strip()
assert head==git('rev-parse','54cc36963').decode().strip() and not git('status','--porcelain')
file='tests/unit/service/test_native_paper_contract_prices.py'; source=(W/file).read_text(encoding='utf-8')
for name in ('ruff_check.log','ruff_format.log','mypy_--strict.log'):
    value=(Q/name).read_text(encoding='utf-8'); assert any(s in value for s in ('All checks passed','already formatted','Success: no issues found'))
class Inverse(ast.NodeTransformer):
    def visit_ImportFrom(self,n):
        if n.module=='contextlib': n.names=[a for a in n.names if a.name!='nullcontext']
        return n
    def visit_Call(self,n):
        self.generic_visit(n)
        if isinstance(n.func,ast.Name) and n.func.id=='nullcontext': n.func.id='_profile_loop_callbacks'; n.args=[ast.Name(id='capsys',ctx=ast.Load())]
        return n
base='77e8bccae855bd635c3e5f8634ebf84e5336dcbd'
old=git('show',base+':'+file).decode('utf-8')
assert ast.dump(Inverse().visit(ast.parse(source)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
assert not git('diff','--name-only',base,head,'--','src','scripts','tests/support','tests/conftest.py')
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD'],cwd=W,check=True)
F=R/'.claude/worktrees/run-price-unprofiled-target2-native'; assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True)
label='DIAG-PRICE-NOPROFILE-T2-ARM-A'; name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'; selector=file+'::'+name
tree=ast.parse((F/file).read_text(encoding='utf-8')); assert len([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name])==1
spec=importlib.util.spec_from_file_location('_root_unprofiled_price_gate',F/'scripts/linux_gate.py'); assert spec and spec.loader
gate=importlib.util.module_from_spec(spec); sys.modules[spec.name]=gate; spec.loader.exec_module(gate)
args=['router-pytest','--leg','A','--target','test2','--label',label,'--','-x',selector]
assert gate._router_job_of(gate._parser().parse_args(args))==gate.RouterJob('pytest','A',('-x',selector),target='test2')
assert not git('status','--porcelain',cwd=F)
proof={'grade':'OBSERVER_OFF_BASELINE_SOURCE_ONLY_NOT_NATIVE_ACCEPTANCE','head':head,'base':base,'worktree':str(F),'one_context_AST_inverse_exact':True,'all_product_tool_peer_data_assertions_and_limits_held':True,'static_source_green_reused_same_bytes':True,'scope':'DIAGNOSTIC_NOT_QUALIFYING','command':args,'test_sha256':hashlib.sha256((F/file).read_bytes()).hexdigest(),'prior_Git_transport_failure':'commit54cc preserved; direct host push verified; no credentials opened/copied/no native repeated'}
out=Q/'FROZEN.json'; assert not out.exists(); out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'; b=hf.read_bytes(); s=b.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: STARTONLY {label} actualfailedPRICE observer-OFF causalbaseline onliteraltest2/root@172.31.0.4/trader-test2/22, OWNDETACHEDclean {str(F).replace(chr(92),"/")} exact{head}. Onewith-contextsubstitution/nullcontext+import; wholemoduleASTinverse/static1GREEN samebytesreused, original94oracles/product/tool/peer/data/history/budgetsheld. EarlierGitMSYSnamedobject/authhelperINFRA stoppedbeforefreeze/native; committedsourcepreserved anddirecthostpushverified/existingGHkeyringvalid/no secretsaccess. OFFICIAL --diagnostic receiptNOTQUALIFYING/currentPG82 notupgraded; noSourceREADY/timer/policy/performance/fullphaseclaim. CLI/selectorAST/sourcepreflightpassed; noothernativejob/.3test. UIDfullenvelope staysauthoritative, authenticatedlocalCoreDATAprojection only; Domain guardstaysliteral. Full5/6acceptedorder/durableresult/restart/recoveryOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1); assert hf.read_bytes()==b; hf.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Start preserved observer-free native price baseline'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R).returncode)
