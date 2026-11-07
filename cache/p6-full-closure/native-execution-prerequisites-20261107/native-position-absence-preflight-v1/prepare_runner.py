from pathlib import Path
import ast,json,hashlib
cache=Path(__file__).parent
old=cache.parent/'native-orders-constructor-v1/run_first6.py'
source=old.read_text(encoding='utf-8')
tree=ast.parse(source)
selection=json.loads((cache/'FIRST_MECHANICS_SELECTION.json').read_text(encoding='utf-8'))
replacements={
'TARGET':"TARGET=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/absence-2e92f-20261107')",
'OUT':'OUT=Path('+repr(str(cache))+')',
'LABEL':"LABEL='P5-POSITION-ABSENCE-MECHANICS23-2E92F-X86'",
'SELECTORS':'SELECTORS='+repr(selection['selectors'])}
lines=source.splitlines()
for node in reversed(tree.body):
 if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in replacements:
  lines[node.lineno-1:node.end_lineno]=[replacements[node.targets[0].id]]
source='\n'.join(lines)+'\n'
source=source.replace("startswith('b3e9e14d5')","startswith('2e92f048b')").replace('literal_cases=6','literal_cases=23').replace("'FIRST6_OUTER_RESULT.json'","'FIRST23_OUTER_RESULT.json'").replace("{'passed':6}","{'passed':23}").replace("'new actual Orders constructor4 plus affected original real Engine constructor2'","'new absence DATA13 plus affected actual position history/reader10'").replace("'constructor only; no paired loan/full publisher/factory/phase acceptance; H1-H5 remains open'","'row/history mechanics only; no Source pass/financial adoption/factory/phase acceptance; H1-H5 remains open'")
ast.parse(source)
target=cache/'run_first23.py'
assert not target.exists()
target.write_text(source,encoding='utf-8')
(cache/'RUNNER_BINDING.json').write_text(json.dumps({'source':'2e92f048b','original_runner':str(old),'original_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'selectors':selection['selectors'],'cases':23,'guards':'original before/after tracked HEAD/index/physical/helper/archive/image/strict report/own CID unchanged'},indent=2)+'\n',encoding='utf-8')
print(target)
