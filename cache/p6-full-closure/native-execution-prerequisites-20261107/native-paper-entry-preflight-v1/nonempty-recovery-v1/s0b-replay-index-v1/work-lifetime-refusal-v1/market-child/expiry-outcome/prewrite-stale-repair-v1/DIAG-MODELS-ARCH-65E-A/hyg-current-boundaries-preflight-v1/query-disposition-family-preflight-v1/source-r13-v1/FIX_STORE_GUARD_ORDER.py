from pathlib import Path
E=Path(__file__).parent;p=E/'candidate/src/trader/store/repos/paper.py';(E/'REVIEWED_MYPY4_paper.py').write_bytes(p.read_bytes())
t=p.read_text(encoding='utf-8')
old='''        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:
            function: FunctionType = fn
            if (
                type(function) is not FunctionType
                or (namespace.get(name) if owner is None else vars(owner).get(name)) is not function
'''
new='''        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:
            if type(fn) is not FunctionType:
                raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
            function: FunctionType = fn
            if (
                (namespace.get(name) if owner is None else vars(owner).get(name)) is not function
'''
assert t.count(old)==1;p.write_text(t.replace(old,new),encoding='utf-8')
s=(E/'SOURCE_STATIC4.py').read_text(encoding='utf-8').replace("'raw-before-static4'","'raw-before-static5'").replace("'SOURCE_STATIC4.json'","'SOURCE_STATIC5.json'")
(E/'SOURCE_STATIC5.py').write_text(s,encoding='utf-8')
p=E/'PROVE_SOURCE_R2.py';(E/'PROVE_SOURCE_R2_BEFORE_STANDALONE_GUARD.py').write_bytes(p.read_bytes());(E/'SOURCE_PROJECTION_R2_BEFORE_STANDALONE_GUARD.json').write_bytes((E/'SOURCE_PROJECTION_R2.json').read_bytes())
t=p.read_text(encoding='utf-8')
needle='typed=loop.body.pop(0)'
replacement='''kind_guard=loop.body.pop(0)
assert dump(kind_guard)==dump(ast.parse('if type(fn) is not FunctionType: raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")').body[0])
typed=loop.body.pop(0)'''
assert t.count(needle)==1;t=t.replace(needle,replacement)
old="assert dump(loop.body[0].test.values[0])==dump(ast.parse('type(fn) is not FunctionType',mode='eval').body)\nloop.body[0].test.values=loop.body[0].test.values[1:]\n"
assert t.count(old)==1;t=t.replace(old,'')
p.write_text(t,encoding='utf-8')
