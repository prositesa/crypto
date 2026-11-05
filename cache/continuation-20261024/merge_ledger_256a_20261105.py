from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/existing-ledger-startup'
HERE=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/existing-ledger-guard/current-main-integration-20261105/merge-main-256a'
TARGET='256a4dc40852ad301b2ecd0985d329822ce19d2f'
def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
def sha(data):return hashlib.sha256(data).hexdigest()
assert git('rev-parse','HEAD').startswith('e8fcb7759')
assert not git('status','--porcelain')
assert git('merge-base','--is-ancestor',TARGET,'origin/main')==''
before=git('rev-parse','HEAD')
names=['src/trader_safebox/ledger.py','src/trader_safebox/sbx.py','src/trader_safebox/data/MANIFEST.toml','tests/unit/store/test_single_writer.py']
pins={n:sha((WORK/n).read_bytes()) for n in names}
HERE.mkdir()
(HERE/'before.json').write_text(json.dumps({'before':before,'target':TARGET,'owned_pins':pins},indent=2)+'\n',encoding='utf-8')
result=subprocess.run(['git','merge','--no-ff','--no-commit',TARGET],cwd=WORK,capture_output=True,text=True,encoding='utf-8')
(HERE/'merge-output.log').write_text(result.stdout+result.stderr,encoding='utf-8')
conflicts=git('diff','--name-only','--diff-filter=U').splitlines()
for name in conflicts:
    for stage in ('1','2','3'):
        data=subprocess.check_output(['git','show',':'+stage+':'+name],cwd=WORK)
        path=HERE/'stages'/stage/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
(HERE/'merge-attempt.json').write_text(json.dumps({'exit':result.returncode,'conflicts':conflicts,'head':git('rev-parse','HEAD')},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'exit':result.returncode,'conflicts':conflicts,'before':before,'target':TARGET}),flush=True)
if result.returncode:
    assert result.returncode==1 and conflicts==['docs/HANDOFF.md'],'unexpected source conflict; stop before resolution'
else:
    assert not conflicts
