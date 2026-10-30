from pathlib import Path
import ast, hashlib, json, subprocess, sys
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'; frozen=base/'native-ir09-ir10-repair'; m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8')); assert m['head'].startswith('40a22ffe8')
control=json.loads((root/'.cache/p6-full-closure/parallel-closure-20261030/control-worker/ir10-production-repair/selectors.json').read_text(encoding='utf-8'))
charter=json.loads((root/'.cache/p6-full-closure/safebox-charter-v1/ir09-expiry/repair-selectors.json').read_text(encoding='utf-8'))
selectors=[r['selector'] for r in control['selectors']]+charter['selectors']+['tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256','tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files']
for selector in selectors:
 name,*parts=selector.split('::'); tree=ast.parse((frozen/'source'/name).read_text(encoding='utf-8'))
 for part in parts: assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part for n in tree.body)==1,selector
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
   arg=n.args[0] if n.args else next(k.value for k in n.keywords if k.arg=='argnames')
   if isinstance(arg,ast.Constant) and isinstance(arg.value,str): assert 'request' not in [s.strip() for s in arg.value.split(',')]
pins={'src/trader_harness/supervisor/control_worker.py':'4ec46da3d0547b967c788dadcf220a047aab0561ca3e5bfacbae219461efac6a','src/trader_safebox/consent/charter.py':'ecc1c3efe00d37fe38271294631ad3fc7b00bb583ea6a9aa88cebb3a96967bfe'}
assert all(m['files'][n]==p for n,p in pins.items())
(base/'ir09-ir10-repair-selector-packet.json').write_text(json.dumps({'head':m['head'],'archive_sha256':m['archive_sha256'],'source':pins,'selectors':selectors,'reason':'ONLY three failed outcomes plus actual changed expiry/replay/URL/cancel ownership inputs and manifest hash changes; original109passes retained, no blanket replay.'},indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run([sys.executable,'-I',str(root/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(frozen),'P6-IR09-IR10-REPAIR-40a','B',*selectors],cwd=root,check=True)
