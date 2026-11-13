from pathlib import Path
E=Path(__file__).parent
p=E/'candidate/src/trader/store/repos/paper.py';(E/'REVIEWED_MYPY3_paper.py').write_bytes(p.read_bytes())
t=p.read_text(encoding='utf-8');a=t.index('        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:');b=t.index('        result: _QueryDisposition',a)
part=t[a:b]
part=part.replace('in operations:\n            if (','in operations:\n            function: FunctionType = fn\n            if (',1)
part=part.replace('type(fn)', 'type(function)').replace(' is not fn',' is not function').replace('fn.__','function.__')
p.write_text(t[:a]+part+t[b:],encoding='utf-8')
s=(E/'SOURCE_STATIC3.py').read_text(encoding='utf-8').replace("'raw-before-static3'","'raw-before-static4'").replace("'SOURCE_STATIC3.json'","'SOURCE_STATIC4.json'")
(E/'SOURCE_STATIC4.py').write_text(s,encoding='utf-8')
p=E/'PROVE_SOURCE_R2.py';(E/'PROVE_SOURCE_R2_BEFORE_TYPED_LOCAL.py').write_bytes(p.read_bytes());(E/'SOURCE_PROJECTION_R2_BEFORE_TYPED_LOCAL.json').write_bytes((E/'SOURCE_PROJECTION_R2.json').read_bytes())
t=p.read_text(encoding='utf-8');needle="assert dump(loop.body[0].test.values[0])==dump(ast.parse('type(fn) is not FunctionType',mode='eval').body)"
insert="""typed=loop.body.pop(0)
assert isinstance(typed,ast.AnnAssign) and dump(typed)==dump(ast.parse('function: FunctionType = fn').body[0])
class FunctionAliasInverse(ast.NodeTransformer):
 def visit_Name(self,n):
  if n.id=='function':n.id='fn'
  return n
loop.body=[FunctionAliasInverse().visit(v)for v in loop.body]
"""
assert t.count(needle)==1;t=t.replace(needle,insert+needle)
t=t.replace("'Store_FunctionType_before_metadata_getters':True", "'Store_FunctionType_before_metadata_getters':True,'Store_typed_same_object_local_no_runtime_cast':True")
p.write_text(t,encoding='utf-8')
