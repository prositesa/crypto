from pathlib import Path
E=Path(__file__).parent
p=E/'candidate/src/trader/store/repos/paper.py'
(E/'REVIEWED_MYPY2_paper.py').write_bytes(p.read_bytes())
t=p.read_text(encoding='utf-8')
old='''        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:
            if (
                (namespace.get(name) if owner is None else vars(owner).get(name)) is not fn
'''
new='''        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:
            if (
                type(fn) is not FunctionType
                or (namespace.get(name) if owner is None else vars(owner).get(name)) is not fn
'''
assert t.count(old)==1;p.write_text(t.replace(old,new),encoding='utf-8')
s=(E/'SOURCE_STATIC2.py').read_text(encoding='utf-8').replace("files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py')","files=('src/trader/store/repos/paper.py',)").replace("'raw-before-static2'","'raw-before-static3'").replace("'SOURCE_STATIC2.json'","'SOURCE_STATIC3.json'")
(E/'SOURCE_STATIC3.py').write_text(s,encoding='utf-8')
p=E/'PROVE_SOURCE_R2.py';(E/'PROVE_SOURCE_R2_BEFORE_TYPE_GUARD.py').write_bytes(p.read_bytes());(E/'SOURCE_PROJECTION_R2_BEFORE_TYPE_GUARD.json').write_bytes((E/'SOURCE_PROJECTION_R2.json').read_bytes())
t=p.read_text(encoding='utf-8');old="assert [v.id for v in loop.target.elts]==['owner','name','fn','code','scope','closure','cells','defaults','keywords'];loop.target.elts=loop.target.elts[1:]"
new=old+"\nassert dump(loop.body[0].test.values[0])==dump(ast.parse('type(fn) is not FunctionType',mode='eval').body)\nloop.body[0].test.values=loop.body[0].test.values[1:]"
assert t.count(old)==1;t=t.replace(old,new).replace("'all4_actual_global_and_class_roles_full_metadata_census':True","'all4_actual_global_and_class_roles_full_metadata_census':True,'Store_FunctionType_before_metadata_getters':True")
p.write_text(t,encoding='utf-8')
