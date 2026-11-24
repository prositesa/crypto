import ast,hashlib,json,pathlib,subprocess,sys
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-d9-v1');root=b/'context-f7';lookup={}
for path in root.rglob('*.py'):
 rel=path.relative_to(root);parts=list(rel.parts)
 if parts[0]=='src':parts=parts[1:]
 parts[-1]=parts[-1][:-3]
 if parts[-1]=='__init__':parts=parts[:-1]
 if parts:lookup['.'.join(parts)]=path
seen={};external={};dynamic=[]
class Imports(ast.NodeVisitor):
 def __init__(self,name,package):self.name=name;self.package=package;self.names=[]
 def visit_If(self,node):
  if (isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING') or (isinstance(node.test,ast.Attribute) and ast.unparse(node.test)=='typing.TYPE_CHECKING'):
   for n in node.orelse:self.visit(n)
  else:self.generic_visit(node)
 def visit_Import(self,node):self.names.extend(a.name for a in node.names)
 def visit_ImportFrom(self,node):
  base=node.module or ''
  if node.level:
   pkg=self.name if self.package else self.name.rpartition('.')[0];parts=pkg.split('.');base='.'.join(parts[:len(parts)-node.level+1]+([base] if base else []))
  if base:
   self.names.append(base)
   self.names.extend(base+'.'+a.name for a in node.names if base+'.'+a.name in lookup)
 def visit_Call(self,node):
  if isinstance(node.func,ast.Attribute) and ast.unparse(node.func).endswith('importlib.import_module'):
   target=node.args[0].value if node.args and isinstance(node.args[0],ast.Constant) else None
   dynamic.append({'from':self.name,'literal':target,'line':node.lineno})
   if isinstance(target,str):self.names.append(target)
  self.generic_visit(node)
queue=['tests.unit.service.trade_core_native_controls']
while queue:
 name=queue.pop()
 if name in seen:continue
 path=lookup.get(name)
 if path is None:
  if name.split('.')[0] not in sys.stdlib_module_names:external.setdefault(name,[])
  continue
 data=path.read_bytes();seen[name]={'path':path.relative_to(root).as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
 visitor=Imports(name,path.name=='__init__.py');visitor.visit(ast.parse(data))
 for dep in visitor.names:
  if dep in lookup:queue.append(dep)
  elif dep.split('.')[0] not in sys.stdlib_module_names:external.setdefault(dep,[]).append(name)
 parts=name.split('.');queue.extend('.'.join(parts[:i]) for i in range(1,len(parts)) if '.'.join(parts[:i]) in lookup)
extra=[]
for name in ['tests/unit/domain/data/exchange_rows_fapi.json','tests/unit/domain/data/exchange_rows_dapi.json']:
 data=subprocess.run(['git','-C','C:/Users/NSDAA/CRYPTO','show','f7e33d38ccfdae2ef12a49d930464aa85691e3a7:'+name],check=True,capture_output=True).stdout;path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);extra.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
result={'head':'f7e33d38ccfdae2ef12a49d930464aa85691e3a7','controls_sha256':seen['tests.unit.service.trade_core_native_controls']['sha256'],'kind':'conservative static imports, all function bodies, excluding TYPE_CHECKING; no module execution','modules':dict(sorted(seen.items())),'third_party_importers':dict(sorted(external.items())),'dynamic_imports':dynamic,'captured_data_readers':extra,'runtime':'UNRUN'}
(b/'prep/CORE-ACTUAL-CLOSURE-F7.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps({'modules':len(seen),'external_roots':sorted({n.split('.')[0] for n in external}),'dynamic':dynamic,'controls_sha256':result['controls_sha256']},indent=2))
