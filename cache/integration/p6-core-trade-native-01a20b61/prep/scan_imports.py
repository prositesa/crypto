import ast, hashlib, json, pathlib, sys
root=pathlib.Path(sys.argv[1]); controls=pathlib.Path(sys.argv[2]); output=pathlib.Path(sys.argv[3])
roots=[root/'src',root]; overrides={'tests.unit.service.trade_core_native_controls':controls,'tests.unit.service.test_trade_wire_page_capacity':controls.parent/'test_trade_wire_page_capacity.py'}
overrides.update({'tests.unit.service.test_trade_wire':output.parent/'readers/test_trade_wire.py','trader_domain.trade_page_budget':output.parent/'readers/trade_page_budget.py'})
seen={}; external={}; missing=[]
def locate(name):
    if name in overrides:return overrides[name]
    for base in roots:
        p=base.joinpath(*name.split('.'))
        if p.with_suffix('.py').is_file():return p.with_suffix('.py')
        if (p/'__init__.py').is_file():return p/'__init__.py'
    return None
class Imports(ast.NodeVisitor):
    def __init__(self):self.names=[]
    def visit_If(self,node):
        if isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING':
            for n in node.orelse:self.visit(n)
        else:self.generic_visit(node)
    def visit_Import(self,node):self.names.extend(a.name for a in node.names)
    def visit_ImportFrom(self,node):
        if node.level:raise RuntimeError('relative import '+repr(node))
        if node.module:
            self.names.append(node.module)
            self.names.extend(node.module+'.'+a.name for a in node.names if locate(node.module+'.'+a.name))
queue=['tests.unit.service.trade_core_native_controls']
while queue:
    name=queue.pop()
    if name in seen:continue
    path=locate(name)
    if path is None:
        if name.split('.')[0] not in sys.stdlib_module_names:external.setdefault(name,[])
        continue
    b=path.read_bytes(); seen[name]={'path':str(path),'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
    visitor=Imports(); visitor.visit(ast.parse(b,filename=str(path)))
    for dep in visitor.names:
        if locate(dep):queue.append(dep)
        elif dep.split('.')[0] not in sys.stdlib_module_names:external.setdefault(dep,[]).append(name)
    parts=name.split('.')
    queue.extend('.'.join(parts[:i]) for i in range(1,len(parts)) if locate('.'.join(parts[:i])))
result={'kind':'conservative-static-all-function-imports-except-TYPE_CHECKING','source_root':str(root),'modules':dict(sorted(seen.items())),'third_party_importers':dict(sorted(external.items())),'runtime':'UNRUN'}
output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'modules':len(seen),'external':external,'output':str(output)},indent=2))
