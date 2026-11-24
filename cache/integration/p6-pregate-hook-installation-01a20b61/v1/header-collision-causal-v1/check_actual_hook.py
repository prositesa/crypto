"""Actual installed workflow AST control only; never imports or runs product code."""
from pathlib import Path
import ast,hashlib,json,re,subprocess,sys,types,datetime
HERE=Path(__file__).resolve().parent
TOOL=Path('C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py')
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'ACTUAL-CONTROL-RED.json'
SOURCE=TOOL.read_bytes(); TREE=ast.parse(SOURCE)
NAMES={'PROJECTION_HELPER_SHA256','TEXT_IO'}
FUNCS={'load_projection_guard','changed_python_lines','strict_projection_findings'}
nodes=[n for n in TREE.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in NAMES for t in n.targets) or isinstance(n,ast.FunctionDef) and n.name in FUNCS]
env={'__file__':str(TOOL),'Path':Path,'hashlib':hashlib,'sys':sys,'types':types,'ast':ast,'re':re}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(TOOL),'exec'),env)
guard=env['load_projection_guard']()
before='\n'.join(['"""Declared tool-control docstring.','old metadata text.','"""','from trader_domain.venue_models import AlgoRequest','','def unchanged():','    return 1','','# unchanged1','# unchanged2','# unchanged3','# unchanged4','# unchanged5','# unchanged6','# unchanged7','# unchanged8','','def project(request: AlgoRequest):','    return request',''])
after=before.replace('old metadata text.','++ b/tests/decoy.py').replace('    return request','    fields = request.model_dump(mode="python")\n    return AlgoRequest.model_validate(fields, strict=True)')
ast.parse(before);ast.parse(after)
expected={i for i,line in enumerate(after.splitlines(),1) if line=='++ b/tests/decoy.py' or 'model_dump' in line or 'model_validate' in line}
path='tests/control_example.py'
repo=HERE/'declared-git-input'
if not repo.exists():
 repo.mkdir();subprocess.run(['git','init','--quiet','--initial-branch=main',str(repo)],check=True)
 (repo/'tests').mkdir();(repo/path).write_text(before,encoding='utf-8')
 def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.STDOUT)
 git('add','--',path)
 git('-c','user.name=Declared Workflow Control','-c','user.email=workflow-control@invalid','-c','commit.gpgsign=false','commit','--quiet','-m','Declared textual before fixture')
 (repo/path).write_text(after,encoding='utf-8')
 git('add','--',path)
 git('-c','user.name=Declared Workflow Control','-c','user.email=workflow-control@invalid','-c','commit.gpgsign=false','commit','--quiet','-m','Declared textual docstring and projection changes')
else:
 def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.STDOUT)
 assert git('show',f'HEAD:{path}').decode()==after
 assert git('show',f'HEAD^:{path}').decode()==before
diff=git('diff','-U0','--no-color','HEAD^','HEAD','--','*.py').decode()
(HERE/'actual-git-U0.diff').write_text(diff,encoding='utf-8')
added,io_files=env['changed_python_lines'](diff)
actual=env['strict_projection_findings']([path],added,lambda p:after,guard)
positive=[str(x) for x in guard.check_source(after,path,changed_lines=expected)]
baseline=[str(x) for x in guard.check_source(before,path,changed_lines=set(range(1,len(before.splitlines())+1)))]
assert len(positive)==1 and not baseline,(positive,baseline)
correct=added.get(path)==expected and 'tests/decoy.py' not in added and len(actual)==1
result={'recorded_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'GREEN' if correct else 'RED','expected_refusal_control':True,'actual_installed_tool':str(TOOL),'actual_tool_sha256':hashlib.sha256(SOURCE).hexdigest(),'actual_helper_sha256':env['PROJECTION_HELPER_SHA256'],'extracts_actual_installed_functions':sorted(FUNCS),'real_git_U0':diff,'valid_python_before_and_after':True,'actual_added_map':{k:sorted(v) for k,v in added.items()},'expected_added_map':{path:sorted(expected)},'actual_hook_findings':actual,'matched_positive_findings':positive,'baseline_findings':baseline,'oracle':'Added docstring content must never change file context; all later additions and their strict projection refusal remain with real destination.','tool_only':True,'product_imports_execution':False,'full_pregate_qualification_native_ssh':False,'source_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
assert not OUT.exists(),OUT
OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'report':str(OUT),'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'actual_added_map':result['actual_added_map'],'expected_added_map':result['expected_added_map'],'actual_hook_findings':actual,'matched_positive_count':len(positive)}))
raise SystemExit(0 if correct else 1)
