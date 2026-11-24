"""Format/check logical source paths and refresh cache-only packet metadata."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
AREA=Path(__file__).parent
RUFF=ROOT/'.venv/Scripts/ruff.exe'
manifest=json.loads((AREA/'SOURCE_PACKAGE.json').read_text(encoding='utf-8'))
checks=[]
chunks=[]
rows=[]
for previous in manifest['paths']:
    path=previous['path']
    current=AREA/'candidate'/path
    old=(AREA/'before'/path).read_bytes()
    content=current.read_bytes()
    result=subprocess.run([str(RUFF),'format','--stdin-filename',path,'-'],input=content,cwd=ROOT,capture_output=True)
    assert result.returncode==0,result.stderr.decode()
    current.write_bytes(result.stdout)
    ast.parse(result.stdout,filename=path)
    check=subprocess.run([str(RUFF),'check','--stdin-filename',path,'-','--output-format','concise'],input=result.stdout,cwd=ROOT,capture_output=True)
    checks.append({'path':path,'exit':check.returncode,'stdout':check.stdout.decode(),'stderr':check.stderr.decode()})
    new=result.stdout
    old_blob=subprocess.check_output(['git','hash-object','--stdin'],input=old,cwd=ROOT).decode().strip()
    new_blob=subprocess.check_output(['git','hash-object','--stdin'],input=new,cwd=ROOT).decode().strip()
    diff=''.join(difflib.unified_diff(old.decode().splitlines(keepends=True),new.decode().splitlines(keepends=True),fromfile='a/'+path,tofile='b/'+path))
    chunks.append('diff --git a/'+path+' b/'+path+'\nindex '+old_blob+'..'+new_blob+' 100644\n'+diff)
    rows.append({'path':path,'base_blob':old_blob,'target_blob':new_blob,'base_sha256':hashlib.sha256(old).hexdigest(),'target_sha256':hashlib.sha256(new).hexdigest()})
patch=''.join(chunks).encode()
manifest['paths']=rows
manifest['patch_sha256']=hashlib.sha256(patch).hexdigest()
manifest['validation']='AST_PARSE_AND_LOGICAL_PATH_RUFF_FORMAT_CHECK_ONLY; PRODUCT_TESTS_UNRUN_PENDING_LINUX'
manifest['prior_6680_paths_byte_identical']=all(subprocess.check_output(['git','show','6680ffb9fb9031a2554e5178874b230a86728fbf:'+p['path']],cwd=ROOT)==(AREA/'before'/p['path']).read_bytes() for p in rows)
kernel=(AREA/'candidate/deploy/router/supervisor.py').read_bytes()
assert hashlib.sha256(kernel).hexdigest()==manifest['kernel_sha256']
(AREA/'brain-role-cli-only.full-index.patch').write_bytes(patch)
(AREA/'SOURCE_PACKAGE.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8',newline='\n')
(AREA/'static-checks.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'patch_sha256':manifest['patch_sha256'],'prior_6680_paths_byte_identical':manifest['prior_6680_paths_byte_identical'],'checks':checks},indent=2))
