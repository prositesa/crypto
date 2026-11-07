import ast,json
from pathlib import Path
C=Path(__file__).parent
s=(C/'run_first23.py').read_text(encoding='utf-8')
selection=json.loads((C/'SOURCE_PROVENANCE_PREFLIGHT.json').read_text(encoding='utf-8'))['selectors']
tree=ast.parse(s);lines=s.splitlines()
for n in reversed(tree.body):
 if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='SELECTORS':
  lines[n.lineno-1:n.end_lineno]=['SELECTORS='+repr(selection)]
s='\n'.join(lines)+'\n'
s=s.replace('absence-2e92f-20261107','absence-source-24903-20261107').replace('P5-POSITION-ABSENCE-MECHANICS23-2E92F-X86','P5-ABSENCE-SOURCE-PROVENANCE2-24903-X86').replace("startswith('2e92f048b')","startswith('2490379fe')").replace('literal_cases=23','literal_cases=2').replace("'FIRST23_OUTER_RESULT.json'","'SOURCE_FIRST2_OUTER_RESULT.json'").replace("{'passed':23}","{'passed':2}").replace('new absence DATA13 plus affected actual position history/reader10','new Source derived-absence refusal1 plus affected native local read1')
ast.parse(s)
p=C/'run_source_first2.py';assert not p.exists();p.write_text(s,encoding='utf-8');print(p)
