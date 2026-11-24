"""Check only the source-lease extension inputs; grant no runtime or budget acceptance."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
P=C/'.cache/p7-claude-provider/continuation-20261124/b6-signin-credential-audit-r5/ttl-proposal'
B=C/'.cache/integration/p6-r234-r5-source-lease-01a20b61/v1'
A=C/'.cache/integration/p6-r234-r5-source-lease-01a20b61/ttl-extension-v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha((B/'ROOT-LEASE-INPUT-PROOF.json').read_bytes())=='b89bbcb795654356363090a634b0ddb3a242e22b65b90c524658c2bfbc336f18'
prior=json.loads((B/'ROOT-LEASE-INPUT-PROOF.json').read_bytes())
assert sha((P/'MANIFEST.json').read_bytes())=='b5f10085ad8e81d5502a201e72d41294445f1053e03c3fecb7c0a511c0966eff'
proposal=json.loads((P/'MANIFEST.json').read_bytes())
patch=P/'TTL.full-index.patch'
assert sha(patch.read_bytes())=='61a291bbce17ccec6bdf6a108c31345a68f9bce1ce065d3bf224a565b7fa3f61'
parent=C/'.cache/p7-claude-provider/continuation-20261124/b6-followup-parent-inspection-20261125/TTL_PUBLICATION_INSPECTION.json'
assert sha(parent.read_bytes())=='4775133fef4b8019f7c4ea25df1281882529af563c03e7cf35e87666106c31fa'
def git(*args,env=None):return subprocess.check_output(['git','-C',str(R),*args],env=env)
head=git('rev-parse','HEAD').decode().strip()
assert head=='bc2bda9e7ed26331bd1fc5e4e7489ec58bee0f14' and not git('status','--porcelain')
rows={row['path']:row for row in proposal['source_paths']}
extra=set(rows)-set(prior['combined_paths'])
assert len(rows)==8 and extra=={'tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_gate_router.py'}
assert len(set(rows)|set(prior['combined_paths']))==31
for name,row in rows.items():
    if name in prior['candidate_after_sha256']:
        assert row['before_sha256']==prior['candidate_after_sha256'][name]
    else:
        assert sha(git('show',head+':'+name))==row['before_sha256']
assert not A.exists()
A.mkdir(parents=True)
shutil.copyfile(B/'read-only-proposal.index',A/'read-only-ttl.index')
env=os.environ.copy();env['GIT_INDEX_FILE']=str(A/'read-only-ttl.index')
subprocess.run(['git','-C',str(R),'apply','--cached','--check',str(patch)],env=env,check=True,capture_output=True)
subprocess.run(['git','-C',str(R),'apply','--cached',str(patch)],env=env,check=True,capture_output=True)
for name,row in rows.items():assert sha(git('show',':'+name,env=env))==row['after_sha256']
changed=set(git('diff','--cached','--name-only',prior['base_head'],env=env).decode().splitlines())
assert changed==set(rows)|set(prior['combined_paths'])
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
proof={'status':'TTL_EXTENSION_SOURCE_INPUTS_EXACT_NO_RUNTIME_GRANT','current_root_head':head,
       'original_lease_base':prior['base_head'],'original_scope29':prior['combined_paths'],
       'extra_paths':sorted(extra),'delta8':sorted(rows),'union31':sorted(changed),
       'six_baseline_before_pins_match_R234_R5':True,'two_extra_current_root_before_pins_match':True,
       'sequential_isolated_index_apply_exact':True,'manifest_sha256':sha((P/'MANIFEST.json').read_bytes()),
       'parent_inspection_sha256':sha(parent.read_bytes()),'tracked_writes_runtime_native_SSH':False,
       'tool_owner_review_and_actual_source_review':'REQUIRED','phase_acceptance':False}
dest=A/'ROOT-EXTENSION-INPUT-PROOF.json'
dest.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'proof_sha256':sha(dest.read_bytes()),'union_paths':len(changed)}))
