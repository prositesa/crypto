from pathlib import Path
import hashlib
import io
import json
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
WORK=ROOT/'.claude/worktrees/p6-arm-installed-role-frozen-031e'
OLD='031e1b51ecc77c12d1452e9e87f06e7ae875b205'
NEW='adbd532870e8fbaf88617b1a6ae45f988c8f63e9'

def git(*args):
    return subprocess.check_output(['git',*args],cwd=WORK)

claim=json.loads((BASE/'ROOT_VERIFICATION_CONTEXT_ADVANCE_CLAIM.json').read_bytes())
assert claim['old_head']==OLD and claim['new_head']==NEW and Path(claim['path'])==WORK
assert WORK.resolve().is_relative_to((ROOT/'.claude/worktrees').resolve())
assert git('rev-parse','HEAD').decode().strip()==OLD
assert git('rev-parse','--abbrev-ref','HEAD').decode().strip()=='HEAD'
assert not git('status','--porcelain','--untracked-files=all').strip()
old_zip=(BASE/'packet-arm-current-v2-source-view/source.zip').read_bytes()
assert hashlib.sha256(old_zip).hexdigest()=='64999f2913cf32558576e407d3f29e46a2294e8ccd618bcd4c4dfb41975c241c'
with zipfile.ZipFile(io.BytesIO(old_zip)) as zipped:
    old={item.filename:zipped.read(item) for item in zipped.infolist() if not item.is_dir()}
assert len(old)==2380 and all((WORK/name).read_bytes()==data for name,data in old.items())
assert all(path.relative_to(WORK).as_posix() in set(old)|{'.git'} for path in WORK.rglob('*') if path.is_file())
changed=set(git('diff','--name-only',OLD,NEW).decode().splitlines())
assert changed=={'docs/HANDOFF.md','scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'}
subprocess.run(['git','-c','core.autocrlf=false','checkout','--detach',NEW],cwd=WORK,check=True)
assert git('rev-parse','HEAD').decode().strip()==NEW
assert not git('status','--porcelain','--untracked-files=all').strip()
archive=git('archive','--format=zip',NEW)
assert hashlib.sha256(archive).hexdigest()=='34cf2c21bd24b625daf9f96935bbc88e2c52a1a8d827b33c4be93eb9893ea0a9'
with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
    new={item.filename:zipped.read(item) for item in zipped.infolist() if not item.is_dir()}
assert len(new)==2380 and set(new)==set(old)
assert all((WORK/name).read_bytes()==data and (WORK/name).stat().st_nlink==1 for name,data in new.items())
result={'state':'OWN_CLEAN_DETACHED_CONTEXT_NOW_EXACT_ADBD',
        'old_head':OLD,'head':NEW,'path':str(WORK),'files':2380,
        'old_all_bytes_recoverable_and_verified':True,'new_actual_git_zip_and_physical_bytes_exact':True,
        'changed_only':sorted(changed),'branch_history_reset_or_force':False,
        'p6_and_uid_source_worktrees_modified':False,
        'directory_name_note':'Historical031 label retained. Source identity is actual registered Gitadbd, not folder name.',
        'native_or_phase_accepted':False}
(BASE/'ACTUAL_ADBD_VERIFICATION_CONTEXT_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
