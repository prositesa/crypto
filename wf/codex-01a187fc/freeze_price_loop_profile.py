from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1'
file='tests/unit/service/test_native_paper_contract_prices.py';base='c67334d99c46061e7d5d318224b94720b3a9d3c2'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==base
env=dict(os.environ);env['MYPYPATH']=str(W/'src');py=str(R/'.venv/Scripts/python.exe')
for args in (['ruff','check','--no-cache',file],['ruff','format','--check',file],['mypy','--strict',file]):
    run=subprocess.run([py,'-I','-B','-X','utf8','-m',*args],cwd=W,env=env,capture_output=True,encoding='utf-8')
    (Q/('STATIC_'+args[0]+'_'+args[1]+'.log')).write_text(run.stdout+run.stderr,encoding='utf-8')
    print((run.stdout+run.stderr)[-2000:]);assert run.returncode==0,args
old=ast.parse(subprocess.check_output(['git','show',base+':'+file],cwd=W).decode('utf-8'))
new=ast.parse((W/file).read_text(encoding='utf-8'))
old_helper=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='_profile_source_completion')
class Inverse(ast.NodeTransformer):
    def visit_FunctionDef(self,node):
        if node.name=='_profile_loop_callbacks':return old_helper
        return self.generic_visit(node)
    def visit_Call(self,node):
        self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='_profile_loop_callbacks':node.func.id='_profile_source_completion'
        return node
assert ast.dump(Inverse().visit(new),include_attributes=False)==ast.dump(old,include_attributes=False)
subprocess.run(['git','diff','--exit-code',base,'--','src','tests/support','tests/conftest.py'],cwd=W,check=True)
host=json.loads((Q/'HOST_API.json').read_text(encoding='utf-8'))
assert host['helper_sha256']==hashlib.sha256((Q/'HELPER.pyfrag').read_text(encoding='utf-8').encode('utf-8')).hexdigest()
proof={'grade':'TEST_DIAGNOSTIC_SOURCE_STATIC_HOST3_GREEN_NATIVE_UNRUN','base':base,
    'whole_module_AST_inverse_exact':True,'94_original_assertions_inputs_timers_product_held':True,
    'observer':'replaces Source-only first16 with actualstdlibHandle._run first256sync callerThread windows during SAME bookwait; no profiler acrossawait/selectorwait; max20Code/count/time rows only',
    'coverage':'all eligible count/cap_reached/right_censored explicit; partial/zero/toolfailure UNKNOWN; overheadunqualified; no wholewait/TCP or leak causal claim from partial windows',
    'host3':'actualSelectorLoop256+originalselectoridle profilerOFF+foreignworker; originalSystemExitidentity/UNWIND; actualpartialcallbackcontextend UNKNOWN; alltoolsrestored',
    'helper_sha256':host['helper_sha256'],'ARM_first16_before':'connect2sTimeout/0HTTPdepth/looplag1287.58ms, overlappingSourceclone.553s doesnotattributewholeloop/TCP; actualRED retained'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md';before=hf.read_bytes();s=before.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/RECON/E11/UID: SAMEPR167 nextcausaldiagnostic SOURCE/static1+actualHOSTstdlib3 GREEN; replacesONLY_source_complete-first16 profiler helper+bookwaitcontextname withactualoriginalasyncio.Handle._run first256callerThread synchronouscallbacks. ProfilerOFFatcallbackReturn/globalcodefirstUNWIND, neveracrossawait/actualSelectoridle; HOSTprovedforeignWorker ignored/originalSystemExitidentity/partialcallbackcontextendUNKNOWN/alltoolsretired. Everyeligiblecallback counted/cap_reached/right_censored explicit; bounded20Code/count/time rows/noargs/locals/body, no wholewait/TCPcause orperformanceclaim. WholemoduleASTinverse tosourcec67 exactafterhelper/callsubstitution; all94originaloracles+product/support/conftest/inputs/limits unchanged. PreviousARMc67 actualbook106BUFFERING/connect2sTimeout/0HTTPdepth/lag1287.58ms/AnyIOunclosed preserved; sourceprofile.553s overlaps/nocauseguessed. CurrentPGnext, no nativeuntilSI9retainednamespace proven safe/newtargetsqualified. Default/finaltrain/full5/6/deployOPEN.\n'
assert hf.read_bytes()==before;hf.write_bytes(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1).encode('utf-8'))
subprocess.run(['git','add',file,'docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','commit','-m','Measure bounded original loop callback cost during book setup'],cwd=W,check=True);subprocess.run(['git','push','origin','codex/p5-native-contract-price'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip();assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
(Q/'FROZEN.json').write_text(json.dumps({'head':head,'helper_sha256':host['helper_sha256'],'test_sha256':hashlib.sha256((W/file).read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8');print('FROZEN',head)
