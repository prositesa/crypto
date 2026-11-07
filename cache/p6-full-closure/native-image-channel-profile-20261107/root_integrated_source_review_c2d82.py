from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-sbox-role-bootstrap'
Q=Path(__file__).resolve().parent
HEAD='c2d82f5384e7f9eede68107c838441b33c1fb81f'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=WORK)
assert git('rev-parse','HEAD').decode().strip()==HEAD
assert not git('status','--porcelain')
image=WORK/'deploy/router/supervisor_image.py'
test=WORK/'tests/unit/deploy/test_image_channel_profile.py'
pins={str(p.relative_to(WORK)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in (image,test)}
assert pins['deploy/router/supervisor_image.py']=='4befb4debefcda43d9d1ac9c03c0b110d00d12dfb866ca9fd1ebda1b0edd20ce'
assert pins['tests/unit/deploy/test_image_channel_profile.py']=='42c3d0f0a2c9acaa460922bd71d7c588b31a0249e6ae12e6f1f65dfed3a52c07'
def nodes(raw):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
before=nodes(git('show','d148cb31c:deploy/router/supervisor_image.py').decode('utf-8'))
after=nodes(image.read_text(encoding='utf-8'))
assert [n for n in before if before[n]!=after.get(n)]==['run_services']
assert set(after)-set(before)=={'_channel_directory_identity','_channel_native','_ImageChannelPolicy'}
oldtests=nodes(git('show','67cfd6283:tests/unit/deploy/test_image_channel_profile.py').decode('utf-8'))
newtests=nodes(test.read_text(encoding='utf-8'))
assert all(newtests.get(n)==v for n,v in oldtests.items())
assert '_root_image_channel_policy_native_case' in oldtests
r={
 'status':'INDEPENDENT_INTEGRATED_COMPONENT_SOURCE_REVIEW_CLOSED_ZERO_FINDINGS',
 'reviewer':'Root01a187fc / win-naji',
 'author':'E11',
 'source_head':HEAD,
 'pins':pins,
 'scope':'Only actual IMAGE closed transport policy producer, native custody and run_services lifetime integration; not inherited parent stack/full PR acceptance',
 'reviewed':['Whole current new producer/helper/class and whole new test file; complete run_services change; actual unchanged _vps_supervisor maintenance constructor',
   'Own native Root resuid/resgid + original LIVE vps Role boot/PID/birth/parent/ns + live owner, rechecked through lifetime; actual Kernel/Role is provenance',
   'Fixed Root0:1001/0750 directory and Root0:0/0600 held nonblocking lock; policy Root0:1001/0440/single-link; closed8 exact peer-table transport bytes only',
   'Anchored nofollow directory dev/ino/mode/UID/GID identity; regular file nlink1 and exact identity/bytes remain strict; actual mkdir/nlink frontier corrected',
   'Atomic complete write/fsync/recheck/replace/parent fsync; owned conditional withdrawal preserves foreign/newer/unreadable names; all actual FD closes attempted once with sticky uncertainty',
   'One original constructor, policy acquired only for normal declared Core + confirmed PID; failure keeps original SSH maintenance and original keys alive; no health/slot/GO-LIVE authority in DATA',
   'Original key/kernel/clock/private process/custody/Role helpers unchanged apart from already reviewed dependency pin; no old function move/split',
   'All original thirteen DATA cases and uncollected native helper ASTs exact67; new ten cases are explicit DATA causals, not Root evidence'],
 'prior_finding':'First boot /run nlink changed at own mkdir; corrected by directory-only stable identity, original failure/bytes retained in directory-identity-remedy-v2',
 'evidence':'Original ordinary13 PASS raw e64eb00d4d6e1438dcf77db04709f7e79851a8a33a8c917f997594c086d11cdd remains bounded. New10 are not yet terminal at this review.',
 'new10_accepted':False,
 'native_root_helper_invocation_released':False,
 'full_pr_or_phase_accepted':False,
 'remaining':'Actual new10 terminal; original governed native policy purpose; current dependency integration/full gates and final image/release/deploy acceptance',
}
p=Q/'ROOT_IMAGE_POLICY_INTEGRATED_SOURCE_REVIEW.json'
assert not p.exists()
raw=(json.dumps(r,indent=2)+'\n').encode('utf-8'); p.write_bytes(raw)
print(json.dumps({'status':r['status'],'sha256':hashlib.sha256(raw).hexdigest(),'pins':pins}))
