from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024';area=cache/'phase4-guard-dependency/fake-guard-proposal/implementation'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(area/'receipt.json')=='a0c9fbb5f00653055f1a740e55dee8d4e44def74b0a6ca157da7b2917a9942b8'
d=json.loads((area/'receipt.json').read_bytes())
resume = '--resume' in sys.argv
if not resume:
    assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain=v1'],cwd=tree,text=True).strip()
for name,pin in d['source_pins'].items():assert sha(tree/name)==pin,('changed source preimage',name)
for name,pin in d['implementation'].items():
    source=Path(pin['cache_file']['path']);assert sha(source)==pin['cache_file']['sha256']
    target=tree/name;ast.parse(source.read_bytes())
    if not resume:
        assert not target.exists()
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
    else:
        assert target.exists()
helper=ast.parse((tree/'tests/invariants/fakes/fake_guard.py').read_bytes())
for node in ast.walk(helper):
    if isinstance(node,ast.ImportFrom):assert node.module and not node.module.startswith(('trader.','trader_domain','tests.'))
    elif isinstance(node,ast.Import):assert all(not n.name.startswith(('trader.','trader_domain','tests.')) for n in node.names)
paths=list(d['implementation'])
python=str(root/'.venv/Scripts/python.exe')
for args in [['-m','ruff','format',*paths],['-m','ruff','check','--fix',*paths],['-m','mypy','--strict',*paths]]:
    result=subprocess.run([python,'-I',*args],cwd=tree)
    if result.returncode:raise SystemExit(result.returncode)
manifest=tree/'src/trader_safebox/data/MANIFEST.toml';text=manifest.read_text(encoding='utf-8')
rows=[]
for name,kind in [('tests/invariants/fakes/__init__.py','FILE'),('tests/invariants/fakes/fake_guard.py','INVARIANT')]:
    assert f'path = "{name}"' not in text
    rows.append(f'[[file]]\npath = "{name}"\nkind = "{kind}"\nsha256 = "{sha(tree/name)}"\n')
manifest.write_text(text.rstrip()+'\n\n# P4 INDEP-02: independently owned pure guard fixture.\n'+'\n'.join(rows),encoding='utf-8',newline='\n')
out=area/'root-application.json';assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_REVIEWED_NEW3_DRAFT_APPLIED_STATIC_GREEN_NATIVE_PENDING','helper_import_boundary':'SI1_ONLY_NO_CORE_ARITHMETIC_CALLBACK','source_files':{p:sha(tree/p) for p in paths},'manifest_new_rows':2,'original_frozen_property':sha(tree/'tests/safebox/frozen/test_guard_properties.py'),'true_native_mutated_decide_proof':'OPEN_AFTER_REAL_BASELINE'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'new_paths':paths,'status':'STATIC_GREEN_NATIVE_PENDING'}),flush=True)
