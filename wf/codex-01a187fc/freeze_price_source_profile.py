from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/source-profile-v1'
f='tests/unit/service/test_native_paper_contract_prices.py'; base='29d8cd7a4437581a6bf3cde39e009038c113210f'
old=subprocess.check_output(['git','show',f'{base}:{f}'],cwd=W).decode('utf-8')
s=(W/f).read_text(encoding='utf-8'); tree=ast.parse(s)
class Inverse(ast.NodeTransformer):
    def visit_With(self,node):
        self.generic_visit(node)
        if len(node.items)==1 and isinstance(node.items[0].context_expr,ast.Call) and isinstance(node.items[0].context_expr.func,ast.Name) and node.items[0].context_expr.func.id=='_profile_source_completion':
            return node.body
        return node
tree.body=[n for n in tree.body if not (isinstance(n,ast.FunctionDef) and n.name=='_profile_source_completion') and not (isinstance(n,ast.Import) and any(alias.name=='cProfile' for alias in n.names))]
tree=Inverse().visit(tree)
assert ast.dump(tree,include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
subprocess.run(['git','diff','--exit-code',base,'--','src','tests/conftest.py','tests/support'],cwd=W,check=True)
host=json.loads((Q/'HOST_API.json').read_text(encoding='utf-8'))
helper=(Q/'HELPER.pyfrag').read_text(encoding='utf-8').encode('utf-8')
assert host['helper_sha256']==hashlib.sha256(helper).hexdigest()
proof={'grade':'SOURCE_AND_ACTUAL_HOST_API_ONLY_PROFILE_NATIVE_UNRUN','base':base,'whole_module_AST_inverse_exact':True,'all94asserts_business_inputs_limits_exact':True,'all_product_support_conftest_bytes_held':True,'profile':'Original synchronous BinanceMarketSource._source_complete exactCode first16 caller-thread completions during original bookwait; enableFalseFalse anddisable onReturn/globalcodefilteredUnwind. Max20Code/count/time rows, noarguments/locals/callers/body orrawdump. Profiler notactive across await. Overhead UNQUALIFIED, no performance acceptance.','host_api_sha256':hashlib.sha256((Q/'HOST_API.json').read_bytes()).hexdigest(),'helper_sha256':host['helper_sha256'],'preparation':'new19charlongline corrected beforestatic readiness; zero observedCode windows nowUNKNOWN; no nativeprep errors hidden.'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); h=b.decode('utf-8'); marker='## Now (current entries only)\n'
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO CLAUDE/ROOT/RECON/E11/UID: Price SAME167 synchronoussource-completion diagnostic SOURCE/static1/actualHOSTAPI2cases GREEN. WholemoduleASTinverse exact29d afterONLYnewprofilehelper/import+bookwaitWith wrapper; all94asserts/business/budgets/product/support/conftest held. Original_source_complete first16 exactCode syncwindows, globalUNWIND filtered/threadbound, profiler OFFoutsidefunction/noawaitspan, max20metadata/no rawdump; no source/math/cache/timingwaiver. CurrentPGthenfailedONE diagnosesactualconnect2s stall/p99looplag1.267s; prior7GREEN held. OriginalREDs retained/no wholecase/performance/default/finaltrain/full5/6/deployacceptance.'
assert marker in h and hf.read_bytes()==b
hf.write_bytes(h.replace(marker,marker+'\n'+entry+'\n',1).encode('utf-8'))
subprocess.run(['git','add',f,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Measure only original synchronous source completions during book preparation'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
subprocess.run(['git','push','origin','codex/p5-native-contract-price'],cwd=W,check=True)
(Q/'FROZEN.json').write_text(json.dumps({'head':head,'helper_sha256':host['helper_sha256'],'test_sha256':hashlib.sha256((W/f).read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print('FROZEN',head)
