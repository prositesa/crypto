from pathlib import Path
import ast,hashlib,json
h=Path(__file__).resolve().parent
r=h.parents[3]
b=h/'paper-config-claim-baseline'
records=[]
for stem in ('memory_store','virtual_account'):
 before=(b/('src/trader/risk/'+stem+'.py')).read_bytes();after=(r/('src/trader/risk/'+stem+'.py')).read_bytes()
 old=ast.parse(before);new=ast.parse(after)
 class Restore(ast.NodeTransformer):
  def visit_ImportFrom(self,node):
   return None if node.module=='trader.risk.paper_config' else node
  def visit_FunctionDef(self,node):
   if stem=='memory_store' and node.name=='paper_configuration':return None
   self.generic_visit(node);return node
  def visit_Assign(self,node):
   if stem=='memory_store' and len(node.targets)==1 and isinstance(node.targets[0],ast.Attribute) and node.targets[0].attr=='_paper_configurations':return None
   self.generic_visit(node);return node
  def visit_AnnAssign(self,node):
   if stem=='memory_store' and isinstance(node.target,ast.Attribute) and node.target.attr=='_paper_configurations':return None
   if stem=='virtual_account' and isinstance(node.target,ast.Name) and node.target.id=='config' and isinstance(node.annotation,ast.Name) and node.annotation.id=='_ConfigState':return None
   return node
  def visit_Call(self,node):
   self.generic_visit(node)
   if stem=='virtual_account' and isinstance(node.func,ast.Name) and node.func.id=='_OwnedVirtual':
    assert len(node.args)==2 and ast.unparse(node.args[1])=='_unregistered_config()'
    node.args=node.args[:1]
   return node
 restored=Restore().visit(new)
 # TYPE_CHECKING retains its older memory/risk_inputs imports after removing the single declared import.
 assert ast.dump(old,include_attributes=False)==ast.dump(restored,include_attributes=False),stem
 def functions(tree,raw):
  lines=raw.splitlines(keepends=True);out={}
  def walk(node,path):
   for child in ast.iter_child_nodes(node):
    if isinstance(child,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
     key=path+(child.name,)
     if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):
      assert key not in out,key
      out[key]=b''.join(lines[child.lineno-1:child.end_lineno])
     walk(child,key)
    else:walk(child,path)
  walk(tree,());return out
 of=functions(old,before);nf=functions(ast.parse(after),after)
 altered={('MemoryRiskRepository','__init__')} if stem=='memory_store' else {('VirtualAccount','_prepare')}
 for key,raw in of.items():
  if key not in altered:assert nf[key]==raw,key
 records.append({'module':stem,'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_sha256':hashlib.sha256(after).hexdigest(),'wholeOldNormalizedASTExact':True,'oldFunctionsByteExactExceptDeclared':len(of)-len(altered),'declaredChanged':['.'.join(k) for k in sorted(altered)]})
receipt={'schema':'paper-config-actual-root-seams-preservation-v2','status':'ACTUAL_NORMALIZED_AST_AND_OLD_FUNCTION_BYTES_EXACT_ONLY','records':records,'scope':'Only declared import/mapinit/newlookup, required _OwnedVirtual.config field and explicit unregistered child at sole old genesis constructor; all old financial/clock/market behavior otherwise exact.'}
with (h/'paper-config-actual-root-seams-preservation.json').open('x',encoding='utf8') as out:out.write(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
