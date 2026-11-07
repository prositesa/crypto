from pathlib import Path
import ast,json,hashlib
D=Path(__file__).parent
Q=D.parent
F=D/'applied-frozen'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
r=json.loads((F/'SOURCE_READY.json').read_text(encoding='utf-8'))
s=(Q/'h5-authority-anchor-remedy/run_architecture13.py').read_text(encoding='utf-8')
vals={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(s).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant)}
for key,val in {'HEAD':r['head'],'READY':sha(F/'SOURCE_READY.json'),'FREEZE':sha(F/'FREEZE.json'),'ZIP':sha(F/'source.zip')}.items():s=s.replace(vals[key],val)
s=s.replace("FROZEN=BASE/'h5-authority-anchor-remedy/frozen'", "FROZEN=BASE/'status-document-oracle-remedy-20261107/applied-frozen'").replace("OUT=BASE/'architecture13-8364'", "OUT=BASE/'status-document-oracle-remedy-20261107/failed-case-native'").replace("LABEL='P6-PRIVATE-SOURCE-CURRENT-ARCH13-8364-X86'", "LABEL='P6-PRIVATE-SOURCE-STATUS-DOC-FAILED1-"+r['head'][:9]+"-X86'")
a=s.index('selector_file=');b=s.index('outer_head=git(',a)
block="""selectors=['tests/architecture/test_status_current_scope.py::test_current_status_has_only_its_exact_named_local_network_rows']
rel,name=selectors[0].split('::')
tree=ast.parse((source/rel).read_text(encoding='utf-8'))
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
assert not node.decorator_list
"""
s=s[:a]+block+s[b:]
s=s.replace("'literal_files':13,'dynamic_case_count':'UNRUN; actual pytest count only','hardening_not_selected':True", "'literal_cases':1,'previously_passed_not_replayed':1407,'hardening_not_selected':True")
s=s.replace('isinstance(passed,int) and passed>0', 'passed==1').replace('Current architecture13 only on actual inherited assembly; no hardening kill/full gate/parent/deployment/phase acceptance','Previously failed status document case only; no fresh whole architecture/full gate/parent/deployment/phase acceptance')
ast.parse(s)
p=D/'run_failed_case.py';p.write_bytes(s.encode('utf-8'));print(sha(p))
