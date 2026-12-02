from pathlib import Path
import ast,copy,subprocess,hashlib,json,builtins
R=Path('C:/Users/NSDAA/Documents/Codex/2026-12-02/p7-failed-4d-repairs');P=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p7-components-20261201/pt-tmp/p7-paper-v3-authority-f3');C=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p7-components-20261201/charter-product-integration-ecefe7-proposal/p7-paper-v3-authority-proposal');PIN='fcdc53eb0a555faa520ff782414a2d95ab177107'
modules={};names={};nodes=[];imports={};visiting=set();done=set();associations=[]
def pathof(mod):return mod.replace('.','/')+'.py'
def exists_root(mod):return (R/pathof(mod)).is_file()
def load(mod):
 if mod in modules:return modules[mod]
 path=pathof(mod);q=subprocess.run(['git','show',PIN+':'+path],cwd=R,capture_output=True)
 if q.returncode:raise RuntimeError('Missing source module '+mod)
 raw=q.stdout.decode();tree=ast.parse(raw);defs={};imps={}
 def imp(n,typing=False):
  if isinstance(n,ast.ImportFrom):
   if n.module=='__future__':return
   for a in n.names:imps[a.asname or a.name]=(n,a,typing)
  elif isinstance(n,ast.Import):
   for a in n.names:imps[a.asname or a.name.split('.')[0]]=(n,a,typing)
 for n in tree.body:
  if isinstance(n,(ast.Import,ast.ImportFrom)):imp(n)
  elif isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING':
   for z in n.body:imp(z,True)
  elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):defs[n.name]=n
  elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):defs[n.target.id]=n
  elif isinstance(n,ast.Assign):
   for t in n.targets:
    if isinstance(t,ast.Name):defs[t.id]=n
  elif isinstance(n,ast.TypeAlias) and isinstance(n.name,ast.Name):defs[n.name.id]=n
 info={'raw':raw,'defs':defs,'imports':imps,'path':path,'sha256':hashlib.sha256(q.stdout).hexdigest()};modules[mod]=info;return info

def unique(mod,name):
 key=(mod,name)
 if key not in names:names[key]='_p9_'+str(len(names))+'_'+name
 return names[key]

def imported(mod,name):
 info=load(mod);n,a,typing=info['imports'][name]
 if isinstance(n,ast.ImportFrom):
  child=(n.module or '')+'.'+a.name
  child_path=R/pathof(child)
  # A from-package module alias must be distinguished from imported values.
  if n.module and n.module.startswith('tests.'):
   package_file=R/pathof(n.module)
   if not package_file.is_file():
    q=subprocess.run(['git','cat-file','-e',PIN+':'+pathof(child)],cwd=R,capture_output=True)
    if q.returncode==0:
     if not exists_root(child):return ('module',child,None)
   if not exists_root(n.module) and not child_path.is_file():
    return ('value',n.module,a.name)
  elif n.module and n.module.startswith('tests') and not exists_root(n.module):return ('value',n.module,a.name)
 alias=unique(mod,name)
 if isinstance(n,ast.ImportFrom):node=ast.ImportFrom(module=n.module,names=[ast.alias(name=a.name,asname=alias)],level=n.level)
 else:node=ast.Import(names=[ast.alias(name=a.name,asname=alias)])
 imports[alias]=(node,typing);return ('existing',alias,None)

def bound_in(function):
 result={a.arg for a in [*function.args.posonlyargs,*function.args.args,*function.args.kwonlyargs]}
 if function.args.vararg:result.add(function.args.vararg.arg)
 if function.args.kwarg:result.add(function.args.kwarg.arg)
 for n in ast.walk(function):
  if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Del)):result.add(n.id)
  elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n is not function:result.add(n.name)
  elif isinstance(n,ast.ExceptHandler) and n.name:result.add(n.name)
  elif isinstance(n,(ast.Global,ast.Nonlocal)):
   for v in n.names:result.discard(v)
 return result

class Rewrite(ast.NodeTransformer):
 def __init__(self,mod):self.mod=mod;self.scope=[]
 def is_global(self,name):return not any(name in s for s in reversed(self.scope))
 def visit_FunctionDef(self,n):return self.function(n)
 def visit_AsyncFunctionDef(self,n):return self.function(n)
 def function(self,n):
  # Decorators/defaults/annotations use the enclosing original module scope.
  n.decorator_list=[self.visit(x) for x in n.decorator_list]
  n.args=self.visit(n.args);n.returns=self.visit(n.returns) if n.returns else None
  self.scope.append(bound_in(n));n.body=[self.visit(x) for x in n.body];self.scope.pop();return n
 def visit_Attribute(self,n):
  if isinstance(n.value,ast.Name) and self.is_global(n.value.id):
   info=load(self.mod)
   if n.value.id in info['imports']:
    kind,m,name=imported(self.mod,n.value.id)
    if kind=='module':return ast.copy_location(ast.Name(id=resolve(m,n.attr),ctx=n.ctx),n)
  return self.generic_visit(n)
 def visit_Name(self,n):
  if isinstance(n.ctx,ast.Load) and self.is_global(n.id):
   info=load(self.mod)
   if n.id in info['defs'] or n.id in info['imports']:
    return ast.copy_location(ast.Name(id=resolve(self.mod,n.id),ctx=n.ctx),n)
  return n

def resolve(mod,name):
 key=(mod,name);info=load(mod)
 if name in info['imports']:
  kind,target,field=imported(mod,name)
  if kind=='existing':return target
  if kind=='value':return resolve(target,field)
  raise RuntimeError('Module used without a member '+mod+':'+name)
 if name not in info['defs']:raise RuntimeError('Missing definition '+mod+':'+name)
 label=unique(mod,name)
 if key in done or key in visiting:return label
 if name.startswith('test_'):raise RuntimeError('Attempted test-suite transplantation '+name)
 visiting.add(key);original=info['defs'][name];node=Rewrite(mod).visit(copy.deepcopy(original))
 if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):node.name=label
 elif isinstance(node,ast.AnnAssign):node.target.id=label
 elif isinstance(node,ast.Assign):
  for t in node.targets:
   if isinstance(t,ast.Name):t.id=unique(mod,t.id)
 elif isinstance(node,ast.TypeAlias):node.name.id=label
 nodes.append(node);visiting.remove(key);done.add(key);associations.append({'module':mod,'name':name,'local_name':label,'source_path':info['path'],'source_sha256':info['sha256'],'original_node_AST_sha256':hashlib.sha256(ast.dump(original).encode()).hexdigest()});return label

exports={name:resolve(mod,name) for mod,name in [('tests.unit.brain.test_candidate_discussion_production','production_world'),('tests.unit.brain.test_final_v2_production','drive'),('tests.unit.brain.test_final_v2_production','final_v2_answer'),('tests.unit.brain.test_final_v2_production','FinalMode')]}
# Exact public names for the chosen helper functions/types only.
public={v:k for k,v in exports.items()}
class Public(ast.NodeTransformer):
 def visit_Name(self,n):
  if n.id in public:n.id=public[n.id]
  return n
 def visit_FunctionDef(self,n):
  self.generic_visit(n);n.name=public.get(n.name,n.name);return n
 def visit_AsyncFunctionDef(self,n):
  self.generic_visit(n);n.name=public.get(n.name,n.name);return n
 def visit_TypeAlias(self,n):self.generic_visit(n);return n
nodes=[Public().visit(n) for n in nodes]
regular=[n for n,onlytype in imports.values() if not onlytype];typed=[n for n,onlytype in imports.values() if onlytype]
header=ast.parse('''"""Original P9 producer fixture functions over public unit DATA only.

Only selected original helper definitions are transplanted/alpha-renamed here.
No test suite, Decision publisher, approval result, model or live request is added.
"""
from __future__ import annotations
from typing import TYPE_CHECKING
''').body
body=header+regular+([ast.If(test=ast.Name(id='TYPE_CHECKING',ctx=ast.Load()),body=typed,orelse=[])] if typed else [])+nodes
module=ast.fix_missing_locations(ast.Module(body=body,type_ignores=[]));raw=ast.unparse(module)+'\n';compile(raw,'paper_v3_fixture.py','exec')
# One required public binder, after actual SettingsFile birth and before original start.
settings_label=names.get(('tests.unit.brain.test_hb1_actual_producers','SettingsFile'))
needle='files = '+str(settings_label)+'(settings_dir, journal, base)';assert raw.count(needle)==1
raw=raw.replace(needle,needle+'\n        runtime.bind_paper_origin_reader(files.current_paper_origin)',1)
dst=P/'tests/unit/service/paper_v3_fixture.py';dst.write_text(raw,encoding='utf-8',newline='\n');compile(raw,str(dst),'exec')
(C/'fixture-source-association.json').write_text(json.dumps({'donor':PIN,'status':'CACHE_ONLY_SELECTED_HELPER_DEFINITIONS_NO_TEST_SUITE','new_path':'tests/unit/service/paper_v3_fixture.py','exports':exports,'definitions':associations,'modules':[{k:v for k,v in x.items() if k in ['path','sha256']} for x in modules.values()],'required_binder':'runtime.bind_paper_origin_reader(files.current_paper_origin) once after realfiles birth before original Runtime.start','bytes':len(raw.encode()),'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8');print('helper',len(raw.encode()),'defs',len(associations),'modules',len(modules));print(exports)
