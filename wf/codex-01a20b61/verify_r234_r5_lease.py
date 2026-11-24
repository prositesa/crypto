"""Verify the exact bounded union before transferring source ownership to P7."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
P=C/'.cache/p7-claude-provider/continuation-20261124'
A=C/'.cache/integration/p6-r234-r5-source-lease-01a20b61/v1'
head='10c663588a10c8424535e22e306e227dd985e49e'
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args,env=None):return subprocess.check_output(['git','-C',str(R),*args],env=env)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
specs=[(P/'b6-composed-final-union-r234/MANIFEST.json','97f6461e5030aafddf24c4aaa42ded65db77d6bb5904102390fbd7a766c73c64'),
       (P/'b6-signin-credential-audit-r5/MANIFEST.json','8807096d097e89a52d59d5029ef9c3b9faf8ca58b78f13edd85e55c19b3817c2')]
packets=[]
for path,pin in specs:
    assert sha(path.read_bytes())==pin
    packets.append(json.loads(path.read_bytes()))
parent=P/'b6-followup-parent-inspection-20261125/FINAL_R234_R5_PUBLICATION_INSPECTION.json'
assert sha(parent.read_bytes())=='f9cb41cf1e2f1c03442cf515e797d13fc13d728d058b9b9a23c815490201e6cf'
inspection=json.loads(parent.read_bytes())
archive_proof=[]
for packet in inspection['packets']:
    for item in packet['archives']:
        archive=Path(item['path'])
        assert sha(archive.read_bytes())==item['sha256']
        with zipfile.ZipFile(archive) as z:
            assert len(z.namelist())==len(set(z.namelist()))==item['members'] and z.testzip() is None
        archive_proof.append({'path':str(archive),'sha256':item['sha256'],'unique_CRC_members':item['members']})
r234={row['path']:row for row in packets[0]['source_paths']}
r5={row['path']:row for row in packets[1]['source_paths']}
assert len(r234)==26 and len(r5)==7 and len(set(r234)&set(r5))==4
union=set(r234)|set(r5)
assert len(union)==29 and union==set(inspection['combined_source_paths'])
eleven=C/'.cache/integration/p6-current-eleven-assembly-01a20b61/combined-v1/MANIFEST.json'
assert sha(eleven.read_bytes())=='c2243368da32029245508daa48a05ccb734daac93bad98e68b7410f62dcce0e3'
assert not union.intersection(json.loads(eleven.read_bytes())['exact11_paths'])
assert 'tests/unit/brain/test_account_properties.py' not in union
before={}
tracked=set(git('ls-tree','-r','--name-only',head).decode().splitlines())
for name in sorted(union):
    pp=PurePosixPath(name)
    assert not pp.is_absolute() and '..' not in pp.parts
    row=r234.get(name) or r5[name]
    if name in r234 and name in r5:
        assert r5[name]['before_sha256']==r234[name]['after_sha256']
    expected=row.get('before_sha256')
    if row.get('new_file'):
        assert name not in tracked and not (R/name).exists()
        before[name]=None
    else:
        actual=git('show',head+':'+name)
        assert sha(actual)==expected and sha((R/name).read_bytes())==expected
        before[name]=expected
assert not A.exists()
A.mkdir(parents=True)
env=os.environ.copy()
env['GIT_INDEX_FILE']=str(A/'read-only-proposal.index')
subprocess.run(['git','-C',str(R),'read-tree',head],env=env,check=True,capture_output=True)
patches=[P/'b6-composed-final-union-r234/B6_COMPOSED_FINAL_UNION_R234.full-index.patch',P/'b6-signin-credential-audit-r5/R5.full-index.patch']
for patch in patches:
    assert patch.is_file()
    subprocess.run(['git','-C',str(R),'apply','--cached','--check',str(patch)],env=env,check=True,capture_output=True)
    subprocess.run(['git','-C',str(R),'apply','--cached',str(patch)],env=env,check=True,capture_output=True)
changed=set(git('diff','--cached','--name-only',head,env=env).decode().splitlines())
assert changed==union
after={}
for name in sorted(union):
    actual=git('show',':'+name,env=env)
    expected=(r5.get(name) or r234[name])['after_sha256']
    assert sha(actual)==expected
    after[name]=expected
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
proof={'status':'EXACT29_BOUNDED_SOURCE_OWNERSHIP_INPUTS_VERIFIED_NO_SOURCE_ADOPTION',
       'base_head':head,'combined_paths':sorted(union),'count':29,'before_sha256':before,'candidate_after_sha256':after,
       'two_packet_sequential_isolated_index_apply_exact':True,'disjoint_combined11_HYG_projection_keys':True,
       'R6_property_file_not_in_scope':True,'archive_proof':archive_proof,
       'manifest_R234':specs[0][1],'manifest_R5':specs[1][1],'parent_inspection_sha256':sha(parent.read_bytes()),
       'tracked_writes_runtime_native_SSH_provider_actions':False,'actual_review_or_phase_acceptance':False}
dest=A/'ROOT-LEASE-INPUT-PROOF.json'
dest.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'paths':len(union),'proof_sha256':sha(dest.read_bytes()),'source_untouched':True}))
