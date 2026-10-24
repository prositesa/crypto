"""Pinned cache-only static source context; no project imports or execution."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[4]
WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
OUT=Path(__file__).with_name('format-key-candidate')
CTX=OUT/'static-context'
ERRORS=Path(__file__).with_name('transaction-owner-candidate')/'src/trader/admin/vault/errors.py'
sha=lambda data:hashlib.sha256(data).hexdigest()
assert sha(ERRORS.read_bytes())=='dcdb5bae4ba24c8660d57b6f4e01871ad022d9b289a6519165140369b7a2992d'
assert not CTX.exists(),'No repeated or overwritten static context'
context={}
for p in sorted((WT/'src').rglob('*.py')):
    rel=p.relative_to(WT)
    raw=p.read_bytes()
    target=CTX/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(raw)
    context[rel.as_posix()]=sha(raw)
for rel in ['tests/__init__.py','tests/unit/__init__.py','tests/unit/vault/__init__.py','pyproject.toml']:
    p=WT/rel
    if p.exists():
        raw=p.read_bytes()
        target=CTX/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(raw)
        context[rel]=sha(raw)
for p in (OUT/'source').rglob('*'):
    if p.is_file():
        target=CTX/p.relative_to(OUT/'source')
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,target)
shutil.copyfile(ERRORS,CTX/'src/trader/admin/vault/errors.py')
files=sorted(p.relative_to(OUT/'source').as_posix() for p in (OUT/'source').rglob('*.py'))
command=[str(ROOT/'.venv/Scripts/python.exe'),'-I','-m','mypy','--strict','--cache-dir',str(OUT/'proof/mypy-cache'),*files]
run=subprocess.run(command,cwd=CTX,capture_output=True)
proof=OUT/'proof/static'
(proof/'mypy.stdout').write_bytes(run.stdout)
(proof/'mypy.stderr').write_bytes(run.stderr)
unchanged=all(sha((WT/rel).read_bytes())==pin for rel,pin in context.items())
receipt={'command':command,'cwd':str(CTX),'returncode':run.returncode,'production_context':context,'context_before_after_unchanged':unchanged,'errors_dependency_sha256':sha(ERRORS.read_bytes()),'new_files':files,'project_import_execution':False}
(proof/'mypy-context.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
assert unchanged
print(run.stdout.decode())
print(run.stderr.decode())
print('exit',run.returncode,'context_files',len(context))
