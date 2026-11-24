"""Fast-forward the owned Phase6 carrier to its exact reviewed ordinary main merge."""
from pathlib import Path
import hashlib
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
S=C/'.claude/worktrees/p6-current-main-01a20b61'
A=C/'.cache/integration/p6-current-main-01a20b61/v1'
before='e62107c3267aa75712f49ab81aa2ee85566436d6'
head='7391ad9a64004bd9ccd32001914b911dc517417b'
for name,expected in (
    ('DELIVERY.json','2f95c410d04ac5cb46226ac28be4d44664c77d6251e01d9f7c955d840c17b816'),
    ('SOURCE-GUARD.json','1e6be93b8e8b4aef6d78a1010ae6d49f7286034141bc531270f0e49199984aab'),
    ('actual-main-context-review-7391.json','5e21f998366624ace165403db0b8b8b4f741a29e4e89ed10bf1d7bd9278db652'),
):
    assert hashlib.sha256((A/name).read_bytes()).hexdigest()==expected
def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args])
assert git(R,'rev-parse','HEAD').decode().strip()==before
assert git(S,'rev-parse','HEAD').decode().strip()==head
assert not git(R,'status','--porcelain') and not git(S,'status','--porcelain')
assert git(R,'branch','--show-current').decode().strip()=='codex/p6-phase-join-01a20b61'
subprocess.run(['git','-C',str(R),'merge-base','--is-ancestor',before,head],check=True,capture_output=True)
assert git(R,'ls-tree','-r',before,'--','src')==git(R,'ls-tree','-r',head,'--','src')
guard=json.loads((A/'SOURCE-GUARD.json').read_bytes())
actual=git(R,'diff','--name-status',before,head).decode().splitlines()
expected=guard['actual_changed_paths']['Root_parent']
actual_non_doc=[line for line in actual if not line.split('\t')[-1].startswith('docs/')]
expected_non_doc=[line for line in expected if not line.split('\t')[-1].startswith('docs/')]
assert actual_non_doc==expected_non_doc
subprocess.run(['git','-C',str(R),'merge','--ff-only',head],check=True,capture_output=True)
assert git(R,'rev-parse','HEAD').decode().strip()==head and not git(R,'status','--porcelain')
subprocess.run(['git','-C',str(R),'push','origin','HEAD:codex/p6-phase-join-01a20b61'],check=True,capture_output=True)
remote=git(R,'ls-remote','origin','refs/heads/codex/p6-phase-join-01a20b61').decode().split()
assert remote[0]==head
proof={'status':'ROOT_CARRIER_FAST_FORWARD_TO_REVIEWED_ORDINARY_MAIN_MERGE',
       'before_head':before,'current_head':head,'current_tree':git(R,'rev-parse','HEAD^{tree}').decode().strip(),
       'root_src_tree_byte_held':True,'actual_non_doc_changes':actual_non_doc,
       'review_sha256':'5e21f998366624ace165403db0b8b8b4f741a29e4e89ed10bf1d7bd9278db652',
       'helper_source_unchanged':git(S,'rev-parse','HEAD').decode().strip()==head and not bool(git(S,'status','--porcelain')),
       'root_clean_remote_exact':True,'normal_base_static':'RUNNING_18192',
       'whole_runtime_native_PAPER_phase_release_deploy':'OPEN'}
dest=A/'ROOT-ADOPTION.json'
assert not dest.exists()
dest.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'head':head,'proof_sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}))
